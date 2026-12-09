import {realpathSync} from 'node:fs';
import {test} from 'node:test';
import {
 DF_BASE, DF_BINDING, DF_DRAFT, DF_FIXED, DF_PLAN, readReviewedDfControl, validateDfControls,
} from '../../scripts/qa-reviewed-df-plan';
import {
 PE_BASE, PE_BINDING, PE_DELTA, PE_DRAFT, PE_FIXED, readReviewedPeControl, validatePeControls,
} from '../../scripts/qa-reviewed-pe-plan';
import {RO_PINS, validateRoControls} from '../../scripts/qa-reviewed-ro';

const root = realpathSync(process.env.QA_EVIDENCE_ROOT ?? process.cwd());

test('DF archive matches the pinned document, split and complete sample binding', () => {
 const read = (path: string) => JSON.parse(readReviewedDfControl(root, path, DF_FIXED[path]).toString('utf8'));
 validateDfControls(read(DF_BASE), read(DF_DRAFT), read(DF_PLAN), read(DF_BINDING));
});

test('PE archive matches the pinned position delta, sample binding and hierarchy draft', () => {
 const read = (path: string) => JSON.parse(readReviewedPeControl(root, path, PE_FIXED[path]).toString('utf8'));
 validatePeControls(read(PE_BASE), read(PE_DELTA), read(PE_BINDING), read(PE_DRAFT));
});

test('RO archive matches the pinned source, collision review and ordered proposal', () => {
 const read = ([path, digest]: readonly [string, string]) =>
  JSON.parse(readReviewedPeControl(root, path, digest).toString('utf8'));
 validateRoControls(read(RO_PINS.base), read(RO_PINS.adapter), read(RO_PINS.patch),
  read(RO_PINS.collision), read(RO_PINS.review), read(RO_PINS.proposal));
});
