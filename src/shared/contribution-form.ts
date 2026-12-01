/** Preserve the contributor's category when sending the public form. */
export function contributionPayload(form:FormData) {
 return {
  kind:form.get('kind'),
  record_url:form.get('record_url')||undefined,
  description:form.get('description'),
  evidence_url:form.get('evidence_url')||undefined,
  website:form.get('website')||'',
 };
}
