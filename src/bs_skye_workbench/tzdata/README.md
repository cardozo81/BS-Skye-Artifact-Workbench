# Recurso público IANA America/Sao_Paulo

Versão tzdb: 2026f. Fonte: https://github.com/eggert/tz/blob/2026f/southamerica (regras Brazil e zona America/Sao_Paulo; somente normalização de espaços). Licença: https://github.com/eggert/tz/blob/2026f/LICENSE — dados em domínio público. Não são dados do Skye nem dependência Python instalada.

`sao_paulo.zi` é o subconjunto fonte. `sao_paulo.tzif` foi gerado com zic (glibc 2.41), opção `-b slim`; SHA-256: `c4eabfbec6a00d9b1674de2f926542d318bb6bc6805097be22f53a435672de2a`.

Reproduzir em ambiente de desenvolvimento com zic: `zic -b slim -d zone-build sao_paulo.zi`, copiar `zone-build/America/Sao_Paulo` como `sao_paulo.tzif` e executar testes de timekeeping. zic não é requisito do produto Windows. Incluir o TZif na distribuição portátil; nenhuma consulta online, instalação ou ajuste de TZPATH em runtime.

Atualizar explicitamente fonte, binário, versão, hash e regressões se regras IANA da zona forem alteradas; nunca inferir offset fixo, nem atualizar silenciosamente em runtime.
