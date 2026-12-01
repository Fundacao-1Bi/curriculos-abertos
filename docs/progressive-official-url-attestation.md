# Atestação documental de URL hospedada por terceiros

Uma URL sob domínio compartilhado não é automaticamente oficial. O gate pode
aceitar uma referência específica somente quando a entrada da fonte no
inventário corrente inclui `official_url_attestation`, com:

- `source_id`, `source_sha256`, `official_url` e `artifact_url` exatamente
  iguais aos dados da fonte na publicação; PDF local correspondente ao hash;
- `method`, `reviewer` e `reviewed_on` (data ISO), indicando a revisão da
  procedência das capturas;
- `authority`: `url` HTTPS em domínio `gov.br` ou `leg.br`, `local_path`,
  `sha256` e `page` da cópia local do documento oficial que cita a URL exata
  da página da fonte;
- `landing_capture`: `url` igual à URL da fonte, `local_path` e `sha256` da
  captura HTML, de até 10 MiB, que contém a URL exata do artefato da fonte.

O verificador restringe caminhos ao workspace, confere hashes, abre a página
indicada do PDF de autoridade e verifica a cadeia de URLs. Não aceita variantes
por simples semelhança do host ou do ID de um documento. Não certifica que as
capturas foram obtidas daquela URL ou que bytes remotos atuais correspondam ao
arquivo: a revisão documentada da procedência e, quando necessária, a prova de
captura/download por hash continuam indispensáveis. A atestação tampouco
comprova vigência, exatidão curricular, censo, amostras ou prontidão da UF.
Não se preenche esta estrutura sem conferência independente das capturas.
