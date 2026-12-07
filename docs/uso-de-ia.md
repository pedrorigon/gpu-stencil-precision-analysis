# Registro do uso de IA

A disciplina permite o uso de IA e exige que ele seja declarado nas apresentações e no relatório final (`docs/01` §5.3). Este registro guarda, por sessão de trabalho, os seis itens mínimos: ferramenta, modo de uso e autonomia, dados fornecidos, fluxo e critérios de aceite, verificação humana, e o que foi produzido. O texto final do relatório resume este registro.

**[PENDENTE] Sessões anteriores.** O trabalho desde 31/10 teve sessões assistidas por IA. O registro completo pode ser reconstruído a partir do histórico e das decisões anteriores do projeto.

## 25/11/2026: auditoria metodológica e implementação do roteiro

| Item | Registro |
|---|---|
| 1. Ferramenta | Claude Code (extensão do VS Code), modelo Claude Opus 5.5 (`claude-opus-5-5`), com subagentes do mesmo modelo na fase de auditoria |
| 2. Modo e autonomia | Primeiro, auditoria somente leitura dos dois repositórios contra o padrão metodológico das aulas, entregue no chat. Depois, com autorização explícita do usuário, implementação autônoma do roteiro P0 a P3, com a instrução de consultar o usuário antes de decisões científicas. Sem acesso ao PCAD e sem medições; os commits vieram depois, com autorização do usuário (DEC-075) |
| 3. Dados fornecidos | Os dois repositórios (estudo e submódulo ReproHPC) e o relatório de boas práticas da disciplina (Aulas 1 a 13), fornecido pelo usuário. Nenhum dado pessoal foi enviado a serviços externos |
| 4. Fluxo e critérios | Cada achado da auditoria foi confirmado por um teste ou simulação que falhava antes da correção. Testes e simulações rodaram localmente (Python, R e Nix) antes e depois de cada mudança. Afirmações da auditoria corrigidas e registradas: a correção do aninhamento, a atribuição da campanha sem cópia final, as tentativas nativas já presentes nas tabelas e, depois do relatório, a referência FP64 por linha, que só ocorre no bloco 1 (DEC-075) |
| 5. Verificação humana | O usuário aprovou a DEC-073 e as decisões D1 a D8 (DEC-075) e autorizou os commits. **[PENDENTE]** A revisão do código e dos resultados pelo usuário e a validação de campo |
| 6. O que a IA produziu | Código e testes do ReproHPC (portão de definições, identidades, reconciliação, motivos de ausência, exclusões, estimativa, `extends`, ambiente herdado, template e guia); no estudo, o modelo para blocos atômicos e a simulação de cobertura, o bootstrap hierárquico do overhead, o extrator com motivos, o dicionário de dados, o check do flake e os documentos `docs/campanhas.md`, `docs/09-emenda-blocos-atomicos.md`, `docs/checklist-figuras.md`, EXP-20261125-01 e o rascunho EXP-20261125-02. A lista completa está no relatório final da sessão e no `docs/06` (DEC-074) |

## 25/11/2026 — Continuidade e preparação da validação integrada

| Item | Registro |
|---|---|
| Ferramenta e autonomia | Codex baseado em GPT-6, usado para continuidade autônoma autorizada. A execução de campo depende de autorização explícita |
| Dados | Histórico local do Claude Code, repositórios, log de GitHub Actions e registros técnicos das submissões já existentes no PCAD |
| Fluxo e aceite | Confronto do histórico com Git e Slurm. Reprodução do erro de CI com uma máscara de dois CPUs, testes dirigidos, confirmação no GitHub Actions e testes locais dos desenhos e da custódia |
| Verificação humana | A autorização e as escolhas constam na DEC-076. A revisão humana desta implementação e a coleta de campo ficam pendentes |
| Produção | Correção de afinidade automática e testes no ReproHPC. No estudo, perfis, layouts e testes de validação, arquivador LFS, desenho do piloto R5, documentação e registro do desfecho das submissões antigas |

## 25/11/2026 — Reorganização do estudo integrado

| Item | Registro |
|---|---|
| Ferramenta e autonomia | Codex baseado em GPT-6. Proposta revisada no chat pelo usuário e implementação local autorizada |
| Dados fornecidos | Código, documentação e configurações dos dois repositórios, diretrizes da disciplina e decisões de escopo do usuário |
| Fluxo e aceite | Inventário do Git, conferência dos contratos, migração, reprodução dos desenhos, build CUDA, testes com recibos e dados sintéticos, checksums e renderização Quarto |
| Verificação humana | O usuário aprovou a reorganização. A revisão de código, o aceite em campo e a interpretação de dados científicos permanecem pendentes |
| Produção | Reorganização das aplicações, perfis e dados, consolidação e análise em R, diário em Quarto, testes e documentação |

## 07/12/2026: revisões independentes do X6 e do X1

| Item | Registro |
|---|---|
| 1. Ferramenta | Claude Code (extensão do VS Code), modelo Claude Opus 5.5 (`claude-opus-5-5`). Dois subagentes do mesmo modelo atuaram como revisores |
| 2. Modo e autonomia | Revisão crítica somente leitura, pedida pelo usuário. Cada revisor começou com contexto limpo, sem as conclusões do autor, e seguiu um protocolo em duas fases: leitura própria antes das interpretações dos autores. Sem acesso a clusters |
| 3. Dados fornecidos | Repositório local: pré-registros, planos, código, edições e brutos. Consulta à literatura na web. Nenhum dado pessoal foi enviado a serviços externos |
| 4. Fluxo e critérios | Recálculos independentes em R e Python a partir dos brutos. O autor conferiu na fonte os achados de maior peso ([revisões independentes](revisoes-independentes/README.md)) |
| 5. Verificação humana | **[PENDENTE]** Decisões do usuário sobre os achados e revisão científica das interpretações do X6 e do X1 |
| 6. O que a IA produziu | Os relatórios, as notas da Fase A e os scripts de recálculo, guardados em `docs/revisoes-independentes/` |
