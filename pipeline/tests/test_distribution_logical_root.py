import gzip
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from distribution import read_publication
from validate_artifact import validate_artifact
from release_check import read_checker_publication


class LogicalBundleRootTest(unittest.TestCase):
    def test_checker_binds_manifest_to_selected_workspace_root(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            root=Path(directory);store=root/'private';candidate=store/'candidate';candidate.mkdir(parents=True)
            decoded=b'{"id":"fixture"}\n';compressed=gzip.compress(decoded,mtime=0)
            (candidate/'items.jsonl.gz').write_bytes(compressed)
            part={'kind':'items','path':'data/bundles/candidate/items.jsonl.gz','sha256':hashlib.sha256(compressed).hexdigest(),'bytes':len(compressed),'decoded_sha256':hashlib.sha256(decoded).hexdigest(),'decoded_bytes':len(decoded),'records':1}
            manifest={'format':'curriculos-abertos/sharded-v1','parts':[part]}
            path=candidate/'snapshot.manifest.json';path.write_text(json.dumps(manifest))
            self.assertEqual(read_checker_publication(root,path,store)['items'],[{'id':'fixture'}])
            with self.assertRaises(FileNotFoundError):read_checker_publication(root,path)
            other=root/'other';other.mkdir()
            with self.assertRaisesRegex(ValueError,'manifest must be inside'):read_checker_publication(root,path,other)
            with self.assertRaisesRegex(ValueError,'inside project root'):read_checker_publication(root,path,Path(outside))
            with self.assertRaisesRegex(ValueError,'inside project root'):read_checker_publication(root,path,root)
            alias=root/'outside-link';alias.symlink_to(Path(outside),target_is_directory=True)
            with self.assertRaisesRegex(ValueError,'inside project root'):read_checker_publication(root,path,alias)

    def test_portable_read_rejects_wrong_roots_and_path_escapes(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=root/'store';(store/'candidate').mkdir(parents=True)
            decoded=b'{"id":"fixture"}\n';compressed=gzip.compress(decoded,mtime=0)
            (store/'candidate'/'items.jsonl.gz').write_bytes(compressed)
            part={'kind':'items','path':'data/bundles/candidate/items.jsonl.gz',
                  'sha256':hashlib.sha256(compressed).hexdigest(),'bytes':len(compressed),
                  'decoded_sha256':hashlib.sha256(decoded).hexdigest(),'decoded_bytes':len(decoded),'records':1}
            manifest={'format':'curriculos-abertos/sharded-v1','parts':[part]}
            path=root/'manifest.json'
            def read(value,storage=store):
                path.write_text(json.dumps(value));return read_publication(root,path,logical_bundle_root=storage)
            self.assertEqual(read(manifest)['items'],[{'id':'fixture'}])
            for name in ('data/bundles/../x.jsonl.gz','data/bundles//x.jsonl.gz',
                         'data/bundles/./x.jsonl.gz','data/bundles/\\x.jsonl.gz',
                         '/data/bundles/x.jsonl.gz','data/other/x.jsonl.gz'):
                with self.subTest(name=name),self.assertRaises(ValueError):read({**manifest,'parts':[{**part,'path':name}]})
            wrong=root/'wrong';wrong.mkdir()
            with self.assertRaises(FileNotFoundError):read(manifest,wrong)
            (wrong/'candidate').symlink_to(store/'candidate',target_is_directory=True)
            with self.assertRaisesRegex(ValueError,'escapes bundle root'):read(manifest,wrong)

    def test_integrity_validator_uses_same_opt_in_mapping(self):
        class Accept:
            def validate(self, _record):pass
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=root/'private';(store/'candidate').mkdir(parents=True)
            (root/'data/schema').mkdir(parents=True);schema=b'{}';(root/'data/schema/1.0.0.json').write_bytes(schema)
            item={'id':'i','source_id':'s','uf':'BR','positions':[{'stage':'EI'}],'evidence':[],'parent_id':None}
            decoded=(json.dumps(item)+'\n').encode();compressed=gzip.compress(decoded,mtime=0)
            (store/'candidate/items.jsonl.gz').write_bytes(compressed)
            part={'kind':'items','path':'data/bundles/candidate/items.jsonl.gz','sha256':hashlib.sha256(compressed).hexdigest(),'bytes':len(compressed),'decoded_sha256':hashlib.sha256(decoded).hexdigest(),'decoded_bytes':len(decoded),'records':1}
            manifest={'format':'curriculos-abertos/sharded-v1','id':'fixture','schema_version':'1.0.0','schema_path':'data/schema/1.0.0.json','schema_sha256':hashlib.sha256(schema).hexdigest(),'sources':[{'id':'s','uf':'BR','stages':['EI']}],'parts':[part],'item_count':1,'source_count':1,'relation_count':0}
            path=root/'manifest.json';path.write_text(json.dumps(manifest));Path(str(path)+'.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest())
            with patch('validate_artifact.validators',return_value={kind:Accept() for kind in ('Source','Learning','Relation')}):
                self.assertEqual(validate_artifact(root,path,logical_bundle_root=store)['status'],'verified_integrity')
                with self.assertRaises(FileNotFoundError):validate_artifact(root,path)


if __name__=='__main__':unittest.main()
