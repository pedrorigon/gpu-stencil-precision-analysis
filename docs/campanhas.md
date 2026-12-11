# Custódia de experimentos

Os recibos do ReproHPC identificam a revisão, os arquivos congelados, o plano, os controles, os ensaios aceitos e os artefatos por alocação. `experiments-raw-output/<experimento>/<nó>/<execução>/` guarda a estrutura materializada. Derivados por execução e sínteses ficam em `experiments-results/`. Pela DEC-080, as validações V05–V13 guardam brutos em `validations/raw-output/<validação>/<nó>/<execução>/` e derivados versionados em `validations/results/`. Os smokes V01–V03 e seus logs ficam em `.reprohpc/validations/` e `.reprohpc/logs/`. O piloto R5 (V13) é uma validação metodológica. Artefatos que estavam em armazenamento temporário ficam preservados com SHA-256 em `.reprohpc/validations/preserved/`.

Mantenha duas cópias verificadas dos brutos científicos e de validação, uma no armazenamento de publicação e outra no controlador. Use `reprohpc results "$RUN" --attest` em cada cópia e compare a lista de recibos. Registre locais, datas e hash do inventário no diário.

## Pacotes em Git LFS

A política DEC-076 admite `experiments-raw-output/<experimento>/<nó>/<execução>.tar.zst` para execuções científicas encerradas sob protocolo registrado. O Git guarda o ponteiro LFS e o arquivo `.tar.zst.sha256`. `.lfsconfig` exclui a árvore de brutos da hidratação padrão.

Pela DEC-104, uma validação também pode ser selada em `validations/raw-output/<validação>/<nó>/<execução>.tar.zst`, com o mesmo comprovante de cota. No lugar do protocolo registrado, o arquivador exige que todo arquivo da execução esteja num `MANIFEST.sha256` dela e confira o hash. Uma divergência conhecida só passa declarada com `--accept-mismatch ARQUIVO` e aparece em `manifest_exceptions`. Arquivos fora da pasta da execução, como a saída do lote do OAR, não entram no pacote.

```bash
python3 experiments/_tools/archive_raw.py "$RUN"
```

Essa verificação calcula o tamanho e SHA-256 do pacote temporário. Quando houver autorização de publicação, acrescente `--publish --usage "$ACCOUNT_STORAGE_RECEIPT"`. A regra fixa do projeto usa um teto de 9.000.000.000 bytes no armazenamento da conta e 2.000.000.000 bytes por arquivo, conforme o plano do projeto. O recibo local vale 15 minutos e precisa declarar `account`, `scope: "account"`, `metric: "stored_bytes_upper_bound"`, `bytes`, `verified_at` e `source`. A evidência deve cobrir todos os repositórios e envios em trânsito. Um total em GiB-horas não fornece esse limite. [Configuração Git LFS](https://github.com/git-lfs/git-lfs/blob/main/docs/man/git-lfs-config.adoc) · [Medição de cota do GitHub](https://docs.github.com/en/billing/concepts/product-billing/git-lfs)

## Restaurar e conferir

Hidrate apenas o pacote selecionado. A variável `ARCHIVE` é o caminho no layout de brutos, relativo à raiz. A extração deve usar um diretório de nó em que a execução ainda esteja ausente.

```bash
git lfs pull -I "$ARCHIVE" -X ""
(cd "$(dirname "$ARCHIVE")" && sha256sum -c "$(basename "$ARCHIVE").sha256")
tar --zstd -xf "$ARCHIVE" -C "$(dirname "$ARCHIVE")"
reprohpc results "${ARCHIVE%.tar.zst}" --inventory
```

Num pacote de validação, confira os manifestos no lugar do inventário; uma divergência declarada aparece como `FAILED`.

```bash
find "${ARCHIVE%.tar.zst}" -name MANIFEST.sha256 -execdir sha256sum --quiet -c MANIFEST.sha256 \;
```

Para uma campanha registrada use `reprohpc campaign init` com a configuração congelada do alvo. Use `campaign amend` para alterações documentadas, `campaign record` para vincular uma execução comprovada e `campaign export` para gerar a cadeia de eventos, W3C PROV e RO-Crate. A revisão científica registra o conjunto final de execuções e suas edições de análise no [diário](../lab-notebook/README.md).
