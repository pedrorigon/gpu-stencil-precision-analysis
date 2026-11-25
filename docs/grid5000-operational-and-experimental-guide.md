# Guia operacional e experimental do Grid’5000

**Consulta em 17 de novembro de 2026 · `America/Sao_Paulo`**

Guia para planejar experimentos científicos em GPUs NVIDIA com OAR e Kadeploy. A revisão incorpora o login SSH em Lille e cinco capturas fornecidas pelo titular. Blocos de comandos que submetem jobs, modificam configurações ou transferem dados são procedimentos para uma campanha futura. A apuração se limita às evidências indicadas na tabela e ao registro da seção 13.

| Evidência | Significado neste guia |
|---|---|
| **Confirmada na documentação** | Política, sintaxe ou capacidade publicada pelo Grid’5000, pelo projeto do software ou pelo fabricante. A fonte indica o escopo. |
| **Validada via SSH** | Observada na sessão de Lille aberta pelo titular, com saída fornecida na conversa. O registro explicita o ator. |
| **Verificada na captura ou em consulta pública/local** | Dado diretamente observado em UMS ou DrawGantt, na API pública ou na estação. A verificação tem a abrangência da fonte e do instante observado. |
| **Relatada informalmente** | Relato de uso por um colega ou hipótese operacional que ainda exige confronto com a regra e o ambiente. |
| **Pendente de confirmação** | Depende da sessão da conta, de resposta do suporte ou de observação em um nó já alocado. |

[Conta](#2-conta-e-permissões) · [SSH](#3-acesso-ssh-e-segurança-operacional) · [Horários e limites](#4-políticas-de-utilização-e-fusos) · [GPUs](#5-inventário-nvidia-e-seleção-de-máquinas) · [OAR](#6-manual-prático-de-oar) · [DrawGantt](#7-disponibilidade-e-histórico-no-drawgantt-e-no-oar) · [Kadeploy](#8-kadeploy-e-controle-do-ambiente) · [Armazenamento](#9-armazenamento-quotas-e-transferência) · [Reprodutibilidade](#10-protocolo-de-reprodutibilidade) · [Pendências](#14-pendências-e-limitações)

## 1. Resumo executivo

- **Frontend.** A política em vigor proíbe VS Code Server e similares, extensões de IA e agentes de desenvolvimento em segundo plano no frontend. Codex e Claude Code são abrangidos quando executados ali como agentes. O lugar documentado para esse uso é um nó computacional reservado. Um agente local deixa de consumir CPU e memória do frontend para inferência e orquestração, mas seus comandos remotos continuam sujeitos às regras do host de destino. [Usage Policy vigente](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Usage_of_sites'_frontend_machines) · [Comunicado de 15/06/2026](https://www.grid5000.fr/w/News#Changes_to_VS_Code_and_AI_Extensions_Usage_on_Frontend)
- **Conta.** A captura autenticada do UMS confirma **`ufrgs` Bronze**, com associação até **16/12/2027**. A política concede uma reserva antecipada por site e até 24 h de antecedência no Bronze. `besteffort` é vedada nesse nível. A sessão SSH confirma `default` em Lille para o grupo, incluindo `chuc` e `chicoree` com `exotic`. A elegibilidade Abaca continua pendente. [Níveis](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Privilege_levels_table) · [UMS](https://api.grid5000.fr/ui/account) · [Abaca](https://www.grid5000.fr/w/Production)
- **Máquinas.** Comece o planejamento em **`chuc`, Lille**, com oito nós A100 SXM4 de 40 GiB na fila `default`. Use **`chifflot-7/8`** para V100 PCIe e **`gemini`** para V100 SXM2. **`chicoree-1`** tem quatro H200 NVL em `default` com `exotic`. As H100 NVL do inventário e as RTX PRO 6000 Blackwell Server Edition estão na Abaca. [Inventário oficial](https://public-api.grid5000.fr/explorer/inventory/) · [Hardware de Lille](https://www.grid5000.fr/w/Lille:Hardware) · [Hardware de Lyon](https://www.grid5000.fr/w/Lyon:Hardware)
- **Horários.** Na fila `default`, 09:00–19:00 dos dias úteis de Paris equivale a **05:00–15:00 em São Paulo no inverno francês** e **04:00–14:00 no verão francês**. Uma hora caracteriza uma dispensa condicional da cota diurna. A noite útil comum tem 14 h nominais. O fim de semana usual de sexta 19:00 a segunda 09:00 tem 62 h nominais. Verifique a capacidade, a cota diurna e o calendário para cada pedido. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Rules_for_the_default_queue) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Restricting_jobs_to_daytime_or_night/week-end_time)
- **Controle experimental.** Use nó inteiro e a imagem de referência com versão fixada quando precisar ajustar parâmetros globais de CPU. O Grid’5000 documenta controles de CPU em runtime com root. Clocks, potência e persistência de GPU exigem suporte do dispositivo e confirmação operacional da escrita. O runbook usa o kernel da imagem de referência. A política veda alterações de BIOS, BMC/IPMI e firmware sem autorização especial. [CPU parameters](https://www.grid5000.fr/w/CPU_parameters) · [Advanced Kadeploy](https://www.grid5000.fr/w/Advanced_Kadeploy) · [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy)
- **Dados.** A captura do UMS mostra **25 GB de soft limit e 100 GB de hard limit por home listado**. Use o disco local para o caminho medido e estágio em NFS para preservar resultados antes do fim do job. Transfira os artefatos por SSH e valide o checksum fora da plataforma antes de liberar o espaço. [Storage](https://www.grid5000.fr/w/Storage) · [SSH](https://www.grid5000.fr/w/SSH#More_advanced_SSH_usage,_handling_files)

## 2. Conta e permissões

**Confirmada documentalmente.** `ufrgs` está no formulário como grupo da Universidade Federal do Rio Grande do Sul, associado ao GPPD ou a outros integrantes da universidade. O *Group Granting Access* (GGA) tem um responsável, pode ter delegados e vincula o prazo da associação, a concessão de acesso e a contabilização do uso. O site administrativo do GGA é independente do site de execução das reservas admitidas. O direito de acesso é pessoal e temporário. O Open Access deixou de aceitar novos pedidos por essa via segundo a página de acesso. [Formulário](https://www.grid5000.fr/w/info/Special:G5KRequestAccountUMS) · [UMS](https://www.grid5000.fr/w/User_Management_Service_documentation) · [Obtenção de conta](https://www.grid5000.fr/w/Grid5000:Get_an_account) · [Condições de uso](https://www.grid5000.fr/w/Grid5000:General_Conditions_of_Use)

| Nível do GGA | Perfil descrito pela política | Reservas antecipadas simultâneas por site | Antecedência máxima até o início | Fila `besteffort` |
|---|---|---:|---|---|
| Gold | Grupos de instituições contribuidoras e colaboradores diretos, além de alguns acessos pagos | 2 | Sem teto de antecedência na tabela | Sim |
| Silver | Outros centros Inria, equipes locais e parceiros enquadrados pelo operador | 2 | 48 h | Sim |
| Bronze | Demais laboratórios e acesso aberto na classificação da política | 1 | 24 h | Vedada |

Esses são limites de reservas **antecipadas** da política, com controle pelo sistema de reserva. A tabela prevê exceção de antecedência para gestores de grupos de tutoriais Silver. O Advanced OAR descreve uma dispensa da contagem para reservas que começam em menos de uma hora, em uma passagem que simplifica o teto geral para dois. Use os números da política por GGA. Confirme com o suporte a aplicação da dispensa no grupo antes de basear um workflow nela. A dispensa diurna de dez minutos da seção 4 trata de outra regra. [Tabela da política](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Privilege_levels_table) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Batch_jobs_vs._advance_reservation_jobs)

**Validada via SSH pelo titular.** O banner de `flille` identificou `ufrgs` e listou `chiclet`, `chifflot`, `chirop` e `chuc` na fila `default`. Listou também `chicoree` na mesma fila com o tipo `exotic`. Para disponibilidade em um intervalo, consulte o OAR. Use o inventário por nó para SKU e VRAM. O resumo do banner de `chifflot` cita P100, e a API confirma V100 nos nós `chifflot-7` e `chifflot-8`. [Getting Started](https://www.grid5000.fr/w/Getting_Started#Discovering_and_visualizing_resources) · [JSON Chifflot](https://public-api.grid5000.fr/stable/sites/lille/clusters/chifflot/nodes.json)

**Verificada nas capturas autenticadas do UMS.** A conta aparece como `ACTIVE`. Em *Groups*, `ufrgs` está marcado como padrão, com `Access Level: bronze`, tipo *Granting Access, Storage* e expiração da associação em `2027-12-16`. `Privileges: standard` no cabeçalho é o privilégio exibido pela interface de conta. O escalonamento usa o nível Bronze na coluna *Access Level* do GGA. A captura de *Affiliations* mostra UFRGS/GPPD, Brasil, vínculo acadêmico iniciado em `2026-03-02`, sem término preenchido, e projeto de computação numérica de alto desempenho. A classificação anterior tratada como hipótese está resolvida para a conta e o grupo apresentados. [Abrir UMS](https://api.grid5000.fr/ui/account) · [Onde o nível aparece](https://www.grid5000.fr/w/News#Important_changes_in_the_privileges_levels_of_users) · [Documentação UMS](https://www.grid5000.fr/w/User_Management_Service_documentation)

O OAR vincula cada job a um projeto que representa o GGA. Com um GGA ativo, a seleção é automática. Para múltiplos GGAs, especifique `--project=ufrgs` para trabalho desse grupo, ou o OAR usa o padrão configurado. Sem padrão, a submissão exige um projeto. Desde março de 2025, o grupo padrão também influencia a **fila implícita** conforme a plataforma associada. Em scripts, indique a fila e o projeto explicitamente. Bronze, Silver e Gold regulam privilégios de uso. A prioridade dinâmica do escalonador e os níveis `p1`–`p4` da Abaca têm critérios próprios. [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Use_--project_for_users_in_multiple_GGAs) · [Mudança de fila padrão](https://www.grid5000.fr/w/News#Change_of_default_queue_based_on_platform) · [Abaca](https://www.grid5000.fr/w/Production#Using_resources)

| Situação para `ufrgs` | Recursos e condições | Base da conclusão |
|---|---|---|
| Confirmado | Login SSH em Lille e elegibilidade `default` nos clusters exibidos. Uma reserva antecipada por site, com início até 24 h no futuro, sujeita a admissão e capacidade. | Saída SSH de Lille, captura UMS Bronze e tabela vigente. |
| Depende do pedido | `chicoree` usa `-t exotic` e filtro de cluster. `-l gpu=1` depende da hierarquia e da GPU livre. Nó inteiro exige todos os recursos computacionais correspondentes. `-t deploy` exige host deployable, alocação e imagem compatível. | Banner de Lille, inventário e manuais OAR/Kadeploy. |
| Vedado pelo nível ou pela política | `besteffort` para Bronze. Agentes e servidores de desenvolvimento no frontend. BIOS/BMC e gravação de firmware requerem exceção formal. | Usage Policy vigente. |
| Pendente de confirmação | Elegibilidade efetiva e prioridade por cluster Abaca, acesso em outros sites ainda sem sessão comprovada, condições adicionais do site para exóticos, limites específicos por projeto e montagens do storage `ufrgs`. | Recursos Explorer com a conta, guia Exotic autenticado, gestor e suporte. |

**Regra conservadora para Abaca.** O anúncio de 2020 vinculava produção a Silver/Gold. As regras de 2024 introduziram prioridades por financiamento. A versão vigente condiciona o acesso ao GGA. A captura Bronze resolve o acesso a `besteffort` pela política geral. Para Abaca, obtenha a indicação atual do Explorer de permissões por cluster antes de depender de H100 ou Blackwell. [Anúncio de 2020](https://www.grid5000.fr/w/News#Important_changes_in_the_privileges_levels_of_users) · [Mudança de 2024](https://www.grid5000.fr/w/News#New_Access_Rules_for_Production_Queue) · [Política vigente](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Rules_for_the_Abaca_(production)_queue) · [Resources Explorer](https://api.grid5000.fr/explorer/selector/)

## 3. Acesso SSH e segurança operacional

| Local ou ação | Política e procedimento |
|---|---|
| Gateway nacional `access.grid5000.fr` | Acesso por chave pública e uso como salto SSH. O nome aponta para `access-north` ou `access-south`, com fingerprints oficiais compartilhados. O destino do shell é o frontend do site. |
| Frontend `f<site>.<site>.grid5000.fr` | Edição leve, gestão de arquivos, consultas oficiais leves e submissão de jobs são funções previstas. Consulte um alvo por vez e prefira a API ou as visualizações oficiais para estado. |
| Sessões e processos persistentes | O Getting Started menciona `tmux` e `screen` para manter uma sessão de job em caso de desconexão. Cargas persistentes de desenvolvimento ou de computação pertencem ao nó reservado. |
| Codex, Claude Code, extensões de IA e servidores auxiliares no frontend | A proibição abrange agentes de desenvolvimento em segundo plano e servidores como VS Code Server ou equivalentes. Trate também execução pontual do próprio agente no frontend como fora do uso autorizado. Compilação pesada, benchmarks e cargas longas pertencem ao nó alocado. A operação de outros daemons ou servidores de usuário no frontend requer esclarecimento específico. |
| Agente na estação com SSH ou HTTPS | SSH documenta comandos pontuais de ferramentas locais via salto e a API fornece consultas programáticas. Para operações de um agente local, avalie cada comando, efeitos e frequência. A documentação consultada não dá autorização específica para orquestração genérica por Codex ou Claude Code via SSH, loops de polling, processos destacados, transferências de runtime ou servidores auxiliares. Encaminhe esses casos ao suporte antes de usar. |
| Nó computacional alocado | A equipe documenta VS Code/IA em nós alocados via OAR, com o frontend como passagem para o nó quando necessário. Qualquer serviço fica sujeito à duração, ao isolamento da alocação e às regras de acesso à rede. Use `oarsh` para recursos parciais no ambiente padrão. |
| Chaves e rede | Valide o fingerprint do gateway e do frontend pelos valores oficiais. Mantenha credenciais locais, sem encaminhamento de agente no salto para as consultas descritas. A Internet da plataforma é compartilhada e monitorada. Atividades que podem disparar alertas ou volumes atípicos devem passar pelo suporte. |

Fontes das regras da tabela. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy) · [News sobre IA](https://www.grid5000.fr/w/News#Changes_to_VS_Code_and_AI_Extensions_Usage_on_Frontend) · [External access](https://www.grid5000.fr/w/External_access) · [SSH](https://www.grid5000.fr/w/SSH) · [Fingerprints SSH](https://www.grid5000.fr/w/SSH_fingerprints) · [Getting Started](https://www.grid5000.fr/w/Getting_Started) · [API](https://www.grid5000.fr/w/API)

**Sanções documentadas.** O operador monitora o uso e pode terminar processos intensivos não autorizados ou servidores persistentes no login sem aviso. O controle semanal de violações de uso pode gerar um e-mail de advertência, sem sanção automática por esse aviso. Uma denúncia operacional pode gerar pedido de correção imediata e término dos jobs em infração. A política também prevê bloqueio da conta por uso fora das regras. O anúncio de junho dizia que a proibição entraria em vigor em breve. A revisão vigente da Usage Policy já a declara em vigor. Dúvidas sobre a conta e sobre um comando automatizado específico cabem ao suporte técnico, com destino, comando, finalidade, efeitos e frequência propostos. [Usage Policy e violações](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Usage_Policy_violations) · [Revisão de 15/10/2026](https://www.grid5000.fr/mediawiki/index.php?title=Grid5000:UsagePolicy&oldid=109471) · [Support](https://www.grid5000.fr/w/Support)

### Do gateway ao nó

**Validada via SSH pelo titular.** `ssh g5k` chega ao gateway nacional e recebe a recusa esperada de abrir uma sessão ali. Use `-J g5k` e um frontend como destino. A cadeia é estação → gateway → frontend do site. No frontend, `oarsub`, `oarstat` e `oarnodes` tratam da instância daquele site. Um cluster é um conjunto de nós, como `chuc`. Um nó é o host físico, como `chuc-1.lille.grid5000.fr`. O acesso ao nó computacional exige alocação e segue as regras de `oarsh` ou `ssh` da seção 6. Para outro site, use seu frontend, por exemplo `flyon.lyon.grid5000.fr` para Lyon ou `fsophia.sophia.grid5000.fr` para Sophia. Confira o fingerprint de cada destino na primeira conexão. [External access](https://www.grid5000.fr/w/External_access) · [Getting Started](https://www.grid5000.fr/w/Getting_Started#Connecting_to_a_Grid.275000_site) · [SSH](https://www.grid5000.fr/w/SSH) · [Fingerprints SSH](https://www.grid5000.fr/w/SSH_fingerprints)

**Verificada localmente em 17/11/2026.** O bloco `Host g5k` de `~/.ssh/config` e `ssh -G g5k` resolvem `access.grid5000.fr:22`, com `IdentitiesOnly yes` e `ForwardAgent no`. A identidade existe com modo `0600` e requer passphrase. `known_hosts` já contém o gateway e Lille, com fingerprints que coincidem com a publicação oficial. A verificação local ainda não encontrou entrada de Lyon. O login e o caminho da identidade ficam na estação. [Fingerprints SSH](https://www.grid5000.fr/w/SSH_fingerprints) · [SSH](https://www.grid5000.fr/w/SSH)

Exemplo validado na sessão do titular. Execute as atribuições na estação. A identidade explícita autentica o cliente no frontend, e a configuração de `g5k` é usada no salto. Digite uma eventual passphrase no terminal. O alerta `LC_CTYPE` visto em Lille foi emitido depois do login e a sessão permaneceu funcional. Use `exit` para encerrá-la. [OpenSSH `ProxyJump`](https://man.openbsd.org/ssh_config#ProxyJump) · [SSH do Grid’5000](https://www.grid5000.fr/w/SSH#Access_machine_configuration)

```bash
g5k_login=$(ssh -G g5k 2>/dev/null | awk '$1 == "user" {print $2; exit}')
g5k_key=$(ssh -G g5k 2>/dev/null | awk '$1 == "identityfile" {sub(/^identityfile /, ""); print; exit}')
ssh -J g5k -l "$g5k_login" -i "$g5k_key" \
  -o IdentitiesOnly=yes -o ForwardAgent=no flille.lille.grid5000.fr
```

### Escopo das consultas autenticadas

| Informação | Consulta mínima | Evidência desta investigação |
|---|---|---|
| Associação, classificação, expiração e quotas da conta | UMS pessoal, *Groups*, *Affiliations* e *Homedir quotas*. | Capturas autenticadas fornecidas pelo titular. |
| Elegibilidade por site e estado da infraestrutura | Banner de sessão, Explorer autenticado, `oarnodes -s HOST` e Status API para cluster escolhido. | Banner de Lille validado pelo titular. GET anônimo do estado de `chicoree` respondeu HTTP 401. |
| Quota e inodes do home do site | `quota` no frontend, consulta leve expressamente documentada. | Quotas de bytes observadas no UMS. Contagem de inodes efetiva pendente. |
| Inventário | GET público por cluster. | Confirmado por HTTPS. |

Antes de uma consulta do agente local via SSH, selecione o comando documentado, confirme o fingerprint e limite a operação à leitura pontual. A tentativa histórica de túnel documentado chegou ao gateway e parou na autenticação não interativa. Nesta revisão `ssh-add -l` confirmou que o processo de ferramentas continua sem agente local acessível. Com a evidência SSH do titular e as capturas disponíveis, nenhuma nova tentativa autenticada foi feita. Nem passphrase nem senhas são necessárias no relatório. [Túnel para a API](https://www.grid5000.fr/w/API#How_to_set_up_an_SSH_Tunnel) · [Storage e quota](https://www.grid5000.fr/w/Storage#/home) · [oarnodes](https://oar.imag.fr/docs/latest/user/commands/oarnodes.html)

## 4. Políticas de utilização e fusos

### Fila `default`

Os horários da política são de `Europe/Paris`, inclusive quando o usuário está fora da França. `America/Sao_Paulo` usa UTC−03:00 na data de consulta. A diferença para Paris é de quatro horas em CET (UTC+01:00) e de cinco em CEST (UTC+02:00). Pelas regras vigentes, o período CEST começa às 01:00 UTC do último domingo de março e termina às 01:00 UTC do último domingo de outubro. Em 2026 as viradas foram **29/03** e **25/10**. Em 2027 serão **28/03** e **31/10** segundo o calendário publicado. Em São Paulo ambas as viradas ocorrem às 22:00 do sábado precedente. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Rules_for_the_default_queue) · [IANA tzdb](https://www.iana.org/time-zones) · [Decreto brasileiro 9.772/2019](https://www2.camara.leg.br/legin/fed/decret/2019/decreto-9772-25-abril-2019-788024-normaatualizada-pe.html) · [Calendário europeu 2027–2031](https://eur-lex.europa.eu/legal-content/PT/TXT/?uri=OJ:C_202601660)

| Janela ou marco | Paris | São Paulo em CET | São Paulo em CEST | Uso na fila `default` |
|---|---|---|---|---|
| Diurna de dia útil francês | 09:00–19:00 | 05:00–15:00 | 04:00–14:00 | Estudos pequenos e preparação. Limite administrativo diário por cluster. |
| Noturna entre dois úteis | 19:00–09:00 do dia seguinte | 15:00–05:00 do dia seguinte | 14:00–04:00 do dia seguinte | Campanhas maiores. Janela nominal de 14 h. `-t night` delimita jobs batch. |
| Fim de semana comum | Sex 19:00–seg 09:00 | Sex 15:00–seg 05:00 | Sex 14:00–seg 04:00 | Janela nominal de 62 h, sujeita à agenda e às transições de fuso. |
| Feriado francês em um dia de semana | Dia civil 00:00–00:00 seguinte | 20:00 da véspera–20:00 | 19:00 da véspera–19:00 | A data fica fora da regra diurna. Pode unir duas janelas noturnas. Confira o calendário aplicado pelo site e pelo OAR. |
| Início da exceção vespertina | 17:00 em dia útil | 13:00 | 12:00 | Jobs submetidos ou extensões pedidas no mesmo dia a partir desse marco podem cruzar 19:00 se houver capacidade. O trecho 17:00–19:00 é dispensado da cota. |
| Exceção matinal | Cruzamento de 09:00, com submissão no mesmo dia civil francês | Cruzamento de 05:00 | Cruzamento de 04:00 | A parte após 09:00 em Paris conta na cota diurna. |

Em dias úteis, a regra geral impede cruzar os limites de 09:00 e 19:00. Há duas dispensas adicionais da cota diurna. A primeira vale para job de até 1 h cuja submissão precede o início em **menos de 10 minutos**. A segunda vale para extensão de até 1 h pedida **nos últimos 10 minutos** do job, descritos na política como menos de 10 minutos antes do fim. Extensões podem ser repetidas nessas condições se houver recursos. A política usa feriados da França. A implementação de feriados regionais, sites fora da França e o comportamento de `day`/`night` nesses dias merecem confirmação no agendador e com o suporte. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Rules_for_the_default_queue) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Restricting_jobs_to_daytime_or_night/week-end_time) · [Feriados franceses](https://www.service-public.gouv.fr/particuliers/vosdroits/F2405)

**Cota diurna.** A unidade é núcleo-hora alocado. O limite publicado é o equivalente a `2 h × número de núcleos do cluster`, em cada dia útil, no intervalo diurno. Em `chuc`, `8 × 32 = 256` núcleos dão `512` núcleos-hora como cálculo de referência. Um nó inteiro de 32 núcleos por 2 h diurnas consome 64 núcleos-hora, antes de dispensas aplicáveis. Some o trecho contado de todos os jobs do usuário naquele cluster, inclusive simultâneos. Use o `usagepolicycheck` para confirmar o cálculo local, a capacidade contabilizada e a aplicação à alocação parcial. A política publicada enuncia a regra em núcleos-hora e as fontes consultadas deixam pendente uma eventual regra adicional específica por GPU, GGA ou site. [Política e verificador](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Tools_which_can_help_you_respect_the_Policy) · [FAQ](https://www.grid5000.fr/w/FAQ) · [Lille:Hardware](https://www.grid5000.fr/w/Lille:Hardware#chuc)

**Relatada informalmente.** Cristiano mencionou cerca de 1 h durante o dia, com possibilidade de extensão, e cerca de 14 h à noite e no fim de semana. A documentação vincula a primeira duração à dispensa de cota, a segunda à janela de uma noite útil comum, e o fim de semana ao próximo limite diurno aplicável. Os limites de 24 h de antecedência e uma reserva por site para Bronze tratam do agendamento antecipado. O walltime é calculado separadamente. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Rules_for_the_default_queue) · [Níveis de privilégio](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Privilege_levels_table)

| Exemplo de planejamento em `default` | Paris | São Paulo | Avaliação da regra |
|---|---|---|---|
| Um nó `chuc` por 3 h diurnas, agendado antes | 10:00–13:00 | CET 06:00–09:00 · CEST 05:00–08:00 | Conta 96 núcleos-hora, com base em 32 núcleos e antes de somar os outros jobs do dia. Verifique o orçamento real, a capacidade e o uso justo. |
| Todo o `chicoree` durante o dia | Por exemplo, 10:00–12:00 | CET 06:00–08:00 · CEST 05:00–07:00 | Um único nó com 64 núcleos dá referência de 128 núcleos-hora para o cluster. Duas horas contabilizadas do nó inteiro atingem essa referência. É um recurso exótico de um nó. |
| Pedido imediato diurno de 1 h | Enviado 10:00, início 10:06, fim 11:06 | CET início 06:06 · CEST início 05:06 | Início em menos de 10 min e duração até 1 h. Dispensa de cota diurna conforme regra. Início às 10:10 ou depois fica fora desse critério. |
| Extensão de uma execução diurna | Fim vigente 11:06. Pedido de +30 min às 11:00 | CET pedido 07:00 · CEST pedido 06:00 | Pedido nos 10 min finais e incremento até 1 h. Exige capacidade e concessão do escalonador. Pode ser deferido parcialmente. |
| Exceção vespertina | Submissão no mesmo dia às 17:05, início 17:30 | CET 13:05 e 13:30 · CEST 12:05 e 12:30 | Pode cruzar 19:00 se houver capacidade. O trecho 17:30–19:00 fica fora da cota. |
| Exceção matinal | Submissão às 08:00 e execução 08:20–10:20 do mesmo dia francês | CET 04:20–06:20 · CEST 03:20–05:20 | Pode cruzar 09:00. O trecho 09:00–10:20 entra na conta. |
| Noite útil comum | 19:00–09:00 do dia seguinte | CET 15:00–05:00 · CEST 14:00–04:00 | Cabe em 14 h nominais. Use a recomendação de até 13 h 30 para acomodar mudanças de estado e overhead. |
| Exemplo de fim de semana Bronze | Sex. 20/11/2026 19:15 até dom. 22/11 07:15 | Sex. 15:15 até dom. 03:15 BRT | Janela ilustrativa de 36 h. Para `-r`, o começo entra na antecedência Bronze a partir de qui. 19/11 às 19:15 em Paris, ou 15:15 em São Paulo. Ainda exige uma vaga de reserva antecipada e um intervalo utilizável. |

Feriados franceses válidos podem prolongar a faixa operacional. Em dia útil, o walltime máximo **da janela diurna inteira** é de 10 h no relógio, com consumo de cota e restrições de escala. Em uma noite comum o intervalo é de 14 h. Para fins de semana, compare o início e o fim em UTC, subtraia overhead, respeite o calendário e confira eventuais regras adicionais. Um job de 36 h que cabe no calendário continua sujeito à admissão, à fila, às reservas conflitantes e ao estado do recurso. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Rules_for_the_default_queue) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Restricting_jobs_to_daytime_or_night/week-end_time)

A regra de cruzamento de 09:00 e 19:00 continua valendo nos exemplos de dispensa de cota. As fontes consultadas deixam pendente um teto adicional de GPUs ou de concorrência para `ufrgs` e o algoritmo de *fair sharing* efetivamente configurado em cada instância `default`. Em Abaca, a documentação descreve prioridade por cluster, duração por nó e prioridade dinâmica por histórico. Um job comum de menor prioridade que já iniciou segue em execução quando chega outro de prioridade superior, conforme o guia de produção. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy) · [Abaca Getting Started](https://www.grid5000.fr/w/Production:Getting_Started) · [Production FAQ](https://www.grid5000.fr/w/Production:FAQ)

| Mecanismo | Como afeta a operação |
|---|---|
| Limite administrativo com verificação posterior | Cota núcleo-hora, limites de cruzamento com exceções, adequação científica e regra de frontend. Jobs aceitos pelo OAR ainda podem incorrer em violação. Use `usagepolicycheck -t` e `usagepolicycheck -l --sites lille` para verificar os próprios jobs e limites. |
| Restrições técnicas de admissão e agendamento | Projeto válido, fila, antecedência e quantidade de reservas antecipadas, propriedades, recursos disponíveis, `exotic`, janelas pedidas por `day`/`night` e limites Abaca. |
| Uso justo e planejamento | Use a duração e a quantidade de recursos suficientes para o objetivo. Evite longa ocupação diurna de exóticos escassos. A documentação recomenda até **13 h 30** para a janela noturna comum por conta de transições de estado. A prioridade de uso justo da Abaca considera o histórico de cada usuário. |
| Nós e concorrência | As fontes gerais definem cota por cluster e teto de reservas antecipadas por site. Deixam pendente um teto universal de nós por job ou de jobs simultâneos. O site, os recursos compatíveis, os filtros e eventuais regras do grupo delimitam a campanha. A operação de vários sites exige jobs em instâncias OAR distintas. |

Fontes dos mecanismos. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR) · [Production FAQ](https://www.grid5000.fr/w/Production:FAQ)

**Conversão verificada localmente.** Com `zoneinfo`, a janela de 27/03/2026 às 19:00 até 30/03 às 09:00 em Paris ficou entre sexta 15:00 e segunda 04:00 em São Paulo, com 61 h reais. A de 23/10 às 19:00 até 26/10 às 09:00 ficou entre sexta 14:00 e segunda 05:00, com 63 h reais. A noite de 17 para 18/11/2026 ficou em 15:00–05:00 BRT, com 14 h. Para automatizar conversões, aplique `ZoneInfo("Europe/Paris")` a cada horário civil francês, converta com `astimezone(ZoneInfo("America/Sao_Paulo"))` e calcule duração pela subtração dos instantes em UTC. Para horários locais ambíguos em outubro, exija offset explícito. Rejeite os horários inexistentes de março. [IANA tzdb](https://www.iana.org/time-zones) · [Regras europeias](https://www.consilium.europa.eu/en/policies/seasonal-time-changes/)

### Abaca, `besteffort` e recursos exóticos

- **Abaca.** Usa recursos próprios em Grenoble, Nancy, Rennes e Sophia. A política condiciona o acesso ao grupo e o Explorer exibe a prioridade por cluster conforme patrocínio. `-q abaca` é a forma atual. Os tetos de prioridade documentados são **`p1` 168 h, `p2` 96 h, `p3` 48 h e `p4` 24 h**. Vale também o teto por nó, que pode ser menor. O filtro de cluster ajuda o OAR a selecionar a maior prioridade disponível para aquele alvo. `-q p2`, por exemplo, pede especificamente o nível `p2` quando elegível. A FAQ descreve *fair sharing* por histórico do usuário, ou *karma*, e partições de walltime. A página de produção indica execução contínua, submetida pelo escalonador, com reserva antecipada e extensão documentadas como exceção para `p1`. A nota de `p1` indica aplicação da extensão somente nas 24 h finais e teto de 168 h para a extensão. Confirme as regras de `p1` e sua elegibilidade com Abaca antes de contar com elas. A Usage Policy exclui a Abaca do mecanismo de exceções da fila `default`. [Abaca](https://www.grid5000.fr/w/Production#Using_resources) · [FAQ Abaca](https://www.grid5000.fr/w/Production:FAQ) · [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy)
- **`besteffort`.** Só para grupos Silver e Gold segundo a política geral, de baixa prioridade e preemptível quando recursos são necessários a um job regular. Em Abaca há condições adicionais conforme o cluster. O plano de medição deve usar alocações regulares para evitar viés de sobrevivência e amostras truncadas. Campanhas grandes em `besteffort` precisam de contato prévio com a equipe. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Rules_for_the_besteffort_queue) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Using_best_effort_mode_jobs)
- **`exotic`.** É um tipo de job para incluir máquinas atípicas na seleção. Use `-t exotic` **e** um filtro de cluster ou host, pois a opção também permite selecionar recursos comuns. As páginas públicas por site documentam o tipo para os candidatos. A página detalhada de exóticos exige login. Confirme limites adicionais de cada cluster antes de uma campanha prolongada ou de ocupação de grande fração do hardware escasso. [Getting Started](https://www.grid5000.fr/w/Getting_Started#Selecting_specific_resources) · [Exotic](https://www.grid5000.fr/w/Exotic) · [Inventário](https://www.grid5000.fr/w/Hardware)
- **Armazenamento e exceções.** A política publica até 14 dias para reservas de discos quando oferecidas, separadas da duração do job de computação. O home é por site, com cota padrão de 25 GB e sem serviço de backup. Para uso fora da política aplicável à fila `default`, use o procedimento formal de solicitação ao comitê. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy) · [Getting Started](https://www.grid5000.fr/w/Getting_Started) · [Exceções](https://www.grid5000.fr/w/Grid5000:SpecialUsage)

## 5. Inventário NVIDIA e seleção de máquinas

**Verificado por HTTPS público.** A busca no inventário global e no Resources Explorer foi cruzada com a leitura dos registros de nós dos **28 clusters** abaixo. Esses registros somam **67 nós e 208 GPUs de interesse**, incluindo os GH200. São 63 V100, 69 A100, 24 H100 NVL, 4 H200 NVL, 4 GH200 e 44 RTX PRO 6000 Blackwell Server Edition. A busca deixou pendente a existência de equipamentos fora do inventário público. B100, B200, B300, GB200, GB300 e Rubin não foram localizados no catálogo consultado. Blackwell identifica a arquitetura da RTX PRO. A adequação depende de precisão, largura de banda, memória e comunicação exigidas pelo experimento. [Inventário global da wiki](https://www.grid5000.fr/w/Hardware) · [Explorer público](https://public-api.grid5000.fr/explorer/inventory/) · [RTX PRO 6000](https://www.nvidia.com/en-us/data-center/rtx-pro-6000-blackwell-server-edition/)

As colunas de GPU, CPU, RAM e rede são **por nó**. Faixas de nomes são inclusivas. Acrescente `.<site>.grid5000.fr` para obter o FQDN. A contagem de CPU indica **soquetes × núcleos físicos por soquete**. O campo de afinidade registra quantas GPUs têm cada valor de `cpu_affinity` na Reference API. Por exemplo, `0:2, 1:2` indica duas GPUs de cada afinidade publicada. Esses números servem para investigar localidade. A quantidade de domínios NUMA e os IDs de CPU, memória, GPU e NIC visíveis no Linux dependem do nó, do boot e da alocação. Um soquete EPYC pode expor mais de um domínio, e Grace Hopper pode expor memória da GPU separadamente. Antes de definir pinning, leia `lscpu -e`, `numactl --hardware`, `/proc/$$/status` e `nvidia-smi topo -m` no nó alocado. [Reference API](https://www.grid5000.fr/w/API#Versioning) · [Exemplo JSON de Chicoree](https://public-api.grid5000.fr/stable/sites/lille/clusters/chicoree/nodes.json) · [NVIDIA Grace tuning](https://docs.nvidia.com/dccpu/grace-perf-tuning-guide/index.html) · [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html)

### 5.1 Fila `default` do Grid’5000

| Site e nós | GPU e VRAM por GPU | CPU | RAM | Rede de experimento | Afinidade publicada | Tipo |
|---|---|---|---:|---|---|---|
| Lille `chuc-1..8` | 4× A100 SXM4, 40 GiB | 1×32 EPYC 7513 | 512 GiB | 2×25 GbE, SR-IOV | `0:4` | `default` [Chuc](https://www.grid5000.fr/w/Lille:Hardware#chuc) |
| Lille `chifflot-7..8` | 2× V100 PCIe, 32 GiB | 2×12 Xeon Gold 6126 | 192 GiB | 2×25 GbE | `0:1, 1:1` | `default` [Chifflot](https://www.grid5000.fr/w/Lille:Hardware#chifflot) |
| Lille `chicoree-1` | 4× H200 NVL, ~140,4 GiB na API, 141 GB HBM3e nominais | 2×32 Xeon 6530P | 1 TiB | 2×25 GbE, SR-IOV | `0:2, 1:2` | `exotic` [Chicoree](https://www.grid5000.fr/w/Lille:Hardware#chicoree) |
| Lyon `gemini-1..2` | 8× V100 SXM2, 32 GiB | 2×20 Xeon E5-2698 v4 | 512 GiB | 10 GbE, SR-IOV | `0:4, 1:4` | `exotic` [Gemini](https://www.grid5000.fr/w/Lyon:Hardware#gemini) |
| Lyon `sirius-1` | 8× A100 SXM4, 40 GiB | 2×64 EPYC 7742 | 1 TiB | 100 GbE | `0:4, 1:4` | `exotic` [Sirius](https://www.grid5000.fr/w/Lyon:Hardware#sirius) |
| Lyon `hydra-1..4` | 1× GH200 Grace Hopper, ~95,6 GiB na API, 96 GB HBM3 nominais | 1×72 Grace A02, AArch64 | 480 GiB | 10 GbE, SR-IOV | `0:1` | `exotic` [Hydra](https://www.grid5000.fr/w/Lyon:Hardware#hydra) |
| Nancy `grouille-1..2` | 2× A100 PCIe, 40 GiB | 2×32 EPYC 7452 | 128 GiB | 25 GbE | `0:1, 1:1` | `exotic` [Grouille](https://www.grid5000.fr/w/Nancy:Hardware#grouille) |
| Nantes `ecotaxe-1..2` | 3× A100 PCIe, 80 GiB | 2×28 EPYC 7453 | 256 GiB | 100 GbE, SR-IOV | `0:1, 1:2` | `exotic` [Ecotaxe](https://www.grid5000.fr/w/Nantes:Hardware#ecotaxe) |

`chifflot-1..6` têm P100. Use filtro de modelo ou host para selecionar a variante V100 do cluster. `gemini` é DGX-1 com NVLink entre GPUs. `sirius` é DGX A100 com NVSwitch no desenho do fabricante. O Grid’5000 anuncia NVLink em `chicoree`. Confirme os pares, a conectividade efetiva e o caminho via PCIe com a topologia do nó. As interfaces InfiniBand de `gemini` e `sirius` aparecem como indisponíveis para experimentos na página atual de Lyon. As taxas publicadas são de interface e a utilização de duas NICs depende da configuração da aplicação e da rede. [Hardware de Lyon](https://www.grid5000.fr/w/Lyon:Hardware) · [Comunicado de Chicoree](https://www.grid5000.fr/w/News#Cluster_Chicoree_is_now_in_default_queue_at_Lille) · [DGX A100](https://docs.nvidia.com/dgx/dgxa100-user-guide/introduction-to-dgxa100.html)

A Reference API de `chicoree-1` informa `power_default_limit` de 600 W por GPU. Use esse número como metadado de inventário e leia o limite vigente no nó alocado antes de interpretar energia ou throttling. [JSON Chicoree](https://public-api.grid5000.fr/stable/sites/lille/clusters/chicoree/nodes.json) · [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html)

**Identificação de Hopper em Lyon.** A wiki global chama a GPU de `hydra` de H200 de 96 GiB. A página do site, o Explorer e o registro por nó identificam o conjunto como **GH200 480GB**, com uma GPU Hopper ligada à CPU Grace por NVLink-C2C. O número 480 refere-se à memória do host na identificação do conjunto. Para H200 NVL x86_64 com HBM3e, a opção documentada é `chicoree-1`. O anúncio de Hydra em 2025 descrevia Debian 11 sem GPU funcional e recomendava a imagem Grace Hopper. O comunicado de 02/07/2026 inclui explicitamente Hydra entre os clusters migrados para Debian 13, em acordo com a ficha atual. A funcionalidade do driver e CUDA no padrão atual do nó ainda precisa de leitura em alocação própria. [Lyon:Hardware](https://www.grid5000.fr/w/Lyon:Hardware#hydra) · [JSON Hydra](https://public-api.grid5000.fr/stable/sites/lyon/clusters/hydra/nodes.json) · [Anúncio de Hydra](https://www.grid5000.fr/w/News#Cluster_%22hydra%22_is_now_in_the_default_queue_in_Lyon) · [Migração Trixie](https://www.grid5000.fr/w/News#Some_clusters_under_Debian_13_%22Trixie%22_environment_by_default_and_migration_maintenance) · [NVIDIA Grace Hopper](https://docs.nvidia.com/dccpu/grace-perf-tuning-guide/index.html)

### 5.2 Fila Abaca com elegibilidade pendente para `ufrgs`

Os nós abaixo são instalados e inventariados. Entre estes candidatos, o teto por nó é de 168 h, salvo as partições de `musa` e `granite` indicadas após a tabela. Aplique o menor valor entre teto do nó e teto do nível de prioridade. Todos têm CPU x86_64. [Explorer público](https://public-api.grid5000.fr/explorer/inventory/) · [Abaca](https://www.grid5000.fr/w/Production)

| Site e nós | GPU e VRAM por GPU | CPU | RAM | Rede de experimento | Afinidade publicada |
|---|---|---|---:|---|---|
| Grenoble `vercors18-1..3` | 2× RTX PRO 6000 Blackwell, ~95,6 GiB | 2×24 Xeon 6520P | 512 GiB | 25 GbE | `0:1, 1:1` [Vercors18](https://www.grid5000.fr/w/Grenoble:Hardware#vercors18) |
| Nancy `granite-1..18` | 2× RTX PRO 6000 Blackwell, ~95,6 GiB | 2×32 EPYC 9355 | 384 GiB | 25 GbE | `0:1, 1:1` [Granite](https://www.grid5000.fr/w/Nancy:Hardware#granite) |
| Nancy `grat-1` | 8× A100 SXM4, 40 GiB | 2×32 EPYC 7513 | 512 GiB | 25 GbE, SR-IOV | `0:4, 1:4` [Grat](https://www.grid5000.fr/w/Nancy:Hardware#grat) |
| Nancy `gratouille-1` | 1× V100 PCIe, 16 GiB | 2×12 Xeon E5-2650 v4 | 128 GiB | 10 GbE, SR-IOV | `1:1` [Gratouille](https://www.grid5000.fr/w/Nancy:Hardware#gratouille) |
| Rennes `abacus9-1` | 4× V100 SXM2, 32 GiB | 2×10 Xeon Silver 4114 | 192 GiB | 10 GbE | `0:4` [Abacus9](https://www.grid5000.fr/w/Rennes:Hardware#abacus9) |
| Rennes `abacus12-1` | 3× V100 PCIe, 32 GiB | 2×20 Xeon Gold 6248 | 384 GiB | 10 GbE | `0:1, 1:2` [Abacus12](https://www.grid5000.fr/w/Rennes:Hardware#abacus12) |
| Rennes `abacus14-1` | 4× V100 PCIe, 32 GiB | 2×12 Xeon Silver 4214 | 384 GiB | 10 GbE | `0:4` [Abacus14](https://www.grid5000.fr/w/Rennes:Hardware#abacus14) |
| Rennes `abacus16-1` | 4× V100 PCIe, 32 GiB | 2×12 Xeon Silver 4214 | 384 GiB | 10 GbE | `0:4` [Abacus16](https://www.grid5000.fr/w/Rennes:Hardware#abacus16) |
| Rennes `abacus21-1` | 3× A100 PCIe, 40 GiB | 2×24 EPYC 7F72 | 512 GiB | 1 GbE | `0:1, 1:2` [Abacus21](https://www.grid5000.fr/w/Rennes:Hardware#abacus21) |
| Rennes `abacus27-1` | 4× H100 NVL, ~93,6 GiB na API, 94 GB HBM3 nominais | 2×24 EPYC 9254 | 512 GiB | 10 GbE | `0:2, 1:2` [Abacus27](https://www.grid5000.fr/w/Rennes:Hardware#abacus27) |
| Rennes `abacus28-1` | 4× V100 SXM2, 32 GiB | 2×16 Xeon Silver 4216 | 384 GiB | 10 GbE | `0:2, 1:2` [Abacus28](https://www.grid5000.fr/w/Rennes:Hardware#abacus28) |
| Rennes `abacus30-1..2` | 8× V100 PCIe, 32 GiB | 2×20 Xeon Gold 6148 | 768 GiB | 1 GbE, SR-IOV | `0:4, 1:4` [Abacus30](https://www.grid5000.fr/w/Rennes:Hardware#abacus30) |
| Sophia `esterel28-1` | 4× V100 SXM2, 32 GiB | 2×12 Xeon Gold 6126 | 384 GiB | 1 GbE + 56 Gb/s IB | `0:4` [Esterel28](https://www.grid5000.fr/w/Sophia:Hardware#esterel28) |
| Sophia `esterel30-1` | 3× V100 PCIe, 32 GiB | 2×8 Xeon Silver 4215 | 384 GiB | 1 GbE + 56 Gb/s IB | `0:1, 1:2` [Esterel30](https://www.grid5000.fr/w/Sophia:Hardware#esterel30) |
| Sophia `esterel36-1` | 3× A100 PCIe, 40 GiB | 2×48 EPYC 7662 | 1 TiB | 1 GbE + 40 Gb/s IB | `0:1, 1:2` [Esterel36](https://www.grid5000.fr/w/Sophia:Hardware#esterel36) |
| Sophia `esterel37-1` | 3× A100 PCIe, 80 GiB | 2×32 EPYC 7513 | 512 GiB | 1 GbE + 40 Gb/s IB | `0:1, 1:2` [Esterel37](https://www.grid5000.fr/w/Sophia:Hardware#esterel37) |
| Sophia `esterel38-1` | 2× A100 PCIe, 80 GiB | 2×32 EPYC 7513 | 512 GiB | 10 GbE + 20 Gb/s IB | `0:1, 1:1` [Esterel38](https://www.grid5000.fr/w/Sophia:Hardware#esterel38) |
| Sophia `esterel42-1` | 8× H100 NVL, ~93,6 GiB | 2×64 Xeon 6710E | 2 TiB | 25 GbE + 40 Gb/s IB | `0:4, 1:4` [Esterel42](https://www.grid5000.fr/w/Sophia:Hardware#esterel42) |
| Sophia `esterel45-1` | 2× RTX PRO 6000 Blackwell, ~95,6 GiB | 2×16 EPYC 9135 | 384 GiB | 25 GbE + 200 Gb/s IB | `0:1, 1:1` [Esterel45](https://www.grid5000.fr/w/Sophia:Hardware#esterel45) |
| Sophia `musa-1..6` | 2× H100 NVL, ~93,6 GiB | 2×24 EPYC 9254 | 512 GiB | 25 GbE + 200 Gb/s IB | `1:2` [Musa](https://www.grid5000.fr/w/Sophia:Hardware#musa) |

**Tetos por nó.** `musa-1..2` 6 h, `musa-3..4` 24 h, `musa-5` 96 h, `musa-6` 168 h. `granite-1..5` 24 h, `granite-6..10` 48 h, `granite-11..18` 168 h. Os 44 aceleradores Blackwell são Server Edition, PCIe Gen5 no produto NVIDIA, com GDDR7 ECC, 96 GB nominais e compute capability 12.0. As H100 NVL suportam ligação NVLink por pares segundo a NVIDIA. O mapa das pontes instaladas e o caminho dos coletivos em cada máquina ficam pendentes. [JSON Musa](https://public-api.grid5000.fr/stable/sites/sophia/clusters/musa/nodes.json) · [JSON Granite](https://public-api.grid5000.fr/stable/sites/nancy/clusters/granite/nodes.json) · [RTX PRO Server Edition](https://www.nvidia.com/en-us/data-center/rtx-pro-6000-blackwell-server-edition/) · [NVL H100 e H200](https://developer.nvidia.com/blog/?p=93686)

### 5.3 Inventário, elegibilidade e estado

| Pergunta | Fonte ou procedimento | Resultado nesta investigação |
|---|---|---|
| O recurso consta como instalado? | Cruzar Hardware, Explorer público e `/stable/sites/<site>/clusters/<cluster>/nodes.json` em `public-api.grid5000.fr`. | Modelo, identificação, VRAM, CPU, RAM, afinidade publicada, filas, `deploy` e teto por nó conferidos para os candidatos. |
| Meu projeto pode usar a fila e o cluster? | Conferir banner do frontend, UMS e Explorer autenticados. Caso necessário, confirmar com suporte, especificando GGA, fila, cluster e tipo de job. | O banner da sessão do titular confirma acesso de `ufrgs` à fila `default` em Lille, incluindo `chifflot`, `chuc` e `chicoree` com `exotic`. Demais sites e Abaca seguem pendentes. |
| Está reservável naquele instante e por todo o intervalo? | Checar eventos do site, Monika/Drawgantt e o estado das reservas no OAR ou no GET oficial, com conta. `Alive` comporta recurso livre ou em uso. Compare a ocupação, o intervalo, a quantidade, o tipo e as propriedades solicitadas. | Endpoints públicos de cadastro responderam. O estado OAR consultado sem sessão devolveu HTTP 401. Disponibilidade momentânea pendente. |

Para coletar uma referência de hardware, faça uma leitura pontual do JSON do cluster e guarde o campo `version` e a data UTC. Esse campo identifica o snapshot devolvido pelo endpoint. Versões podem diferir entre clusters e da wiki gerada. Para obter estado, o endpoint é o caminho `/stable/sites/<site>/clusters/<cluster>/status` em `api.grid5000.fr`. A API externa autenticada usa HTTPS e o acesso a partir do frontend usa a autenticação descrita na página da API. Use a interface pessoal para autenticação fora da plataforma e mantenha senhas fora de comandos, logs e histórico. [Status](https://www.grid5000.fr/w/Status) · [API e autenticação](https://www.grid5000.fr/w/API) · [Status API](https://www.grid5000.fr/w/API_tutorial#Status_API)

### 5.4 Escolha para cada hipótese

| Objetivo | Candidato inicial | Condição para usar como referência |
|---|---|---|
| Baseline CUDA x86_64, uma GPU e repetição em vários nós | Lille `chuc` | A100 SXM4 de 40 GiB, oito nós equivalentes no inventário. Fixe GPU e nó por bloco, depois replique em outros nós para medir variabilidade. |
| Contraste de memória com A100 PCIe de 80 GiB | Nantes `ecotaxe` | Três GPUs por nó e rede de 100 GbE. Ao comparar com `chuc`, trate CPU, formato, VRAM e topologia como fatores que mudam juntos. Use `grouille` como candidato A100 PCIe de 40 GiB. |
| Volta e compatibilidade com código legado | Lille `chifflot-7/8` ou Lyon `gemini` | PCIe para o primeiro, SXM2/NVLink e oito GPUs para o segundo. Planeje CUDA 12.9 ou anterior e driver legado, conforme seção 8. |
| Multi-GPU Ampere no mesmo nó | Lyon `sirius` | Oito A100 em DGX e medição de energia anunciada pelo site. A replicação entre hosts equivalentes fica limitada pelo inventário de um nó. |
| Hopper x86_64 e maior VRAM por GPU | Lille `chicoree-1` | H200 NVL e quatro GPUs em um nó. Use alocação inteira para topologia e controles globais. Repetições independentes no mesmo host sustentam conclusões sobre esse host. |
| Hopper ARM64 e coerência CPU–GPU | Lyon `hydra` | Use como experimento de arquitetura Grace Hopper com binários AArch64. Valide a imagem, a topologia de memória e o driver antes da campanha. |
| H100 NVL e comunicação entre nós | Sophia `musa` | Com acesso Abaca, seis nós de duas GPUs e IB de 200 Gb/s. Confirme tetos de walltime por nó, interface ativa e caminhos NCCL/UCX. Para oito GPUs no mesmo host, considere `esterel42-1`. |
| Blackwell e repetição em mais hosts | Nancy `granite` | Com acesso Abaca, 18 nós de duas RTX PRO 6000. `vercors18` tem três nós Intel e `esterel45-1` tem IB de 200 Gb/s para estudos de E/S ou comunicação com participantes compatíveis. |

Uma GPU física com `-l gpu=1` é adequada a validação funcional e a estudos que aceitam compartilhar o host. Mesmo com a GPU reservada, memória de host, PCIe, I/O, rede, potência e resfriamento podem sofrer interferência. Para resultados comparáveis, valide a política de isolamento, a topologia e a disponibilidade antes de escolher a menor alocação que representa o desenho experimental. [Reserva de GPU](https://www.grid5000.fr/w/GPUs_on_Grid5000#Reserving_GPUs) · [Variabilidade entre GPUs](https://doi.org/10.1109/SC41404.2022.00070)

Para HPC com FP64, A100 e Hopper são candidatos iniciais em razão das unidades FP64 e Tensor Cores adequados a esse modo. Para precisão mista, inferência ou kernels específicos de `sm_120`, inclua a RTX PRO 6000. Use a precisão efetiva, o tipo de unidades e o tráfego de dados na comparação. A compute capability expressa compatibilidade e recursos da arquitetura. [A100](https://www.nvidia.com/content/dam/en-zz/Solutions/Data-Center/a100/pdf/nvidia-a100-datasheet-us-nvidia-1758950-r4-web.pdf) · [H100 e H200 NVL](https://developer.nvidia.com/blog/?p=93686) · [RTX PRO 6000](https://www.nvidia.com/en-us/data-center/rtx-pro-6000-blackwell-server-edition/)

## 6. Manual prático de OAR

Cada site tem sua instância. O shell do frontend manipula jobs do site. Os comandos desta seção exigem o site correspondente e são exemplos para uso futuro. O recurso básico é o núcleo, e um pedido `host=1` aloca o computador inteiro, incluindo GPUs. `nodes` é alias de `host`. `walltime=HH:MM:SS` é a duração pedida a partir do início do job. O formato aceita horas abreviadas, mas use a forma completa nos scripts. Reserve tempo para coleta e cópia antes do fim. [Getting Started](https://www.grid5000.fr/w/Getting_Started#Reserving_resources_with_OAR:_the_basics) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR)

| No SLURM | No OAR em Grid’5000 |
|---|---|
| `sbatch` e diretivas `#SBATCH` | `oarsub` com comando ou `oarsub -S ./script.sh` e diretivas `#OAR`. |
| `salloc`/`srun` para sessão interativa | `oarsub -I` abre shell no primeiro nó. Com `-t deploy`, o primeiro shell fica no frontend de submissão. |
| `--nodes`, `--gres=gpu:...`, `--constraint` | `-l host=N` para nó inteiro, `-l host=1/gpu=K` para GPUs de um mesmo nó, `-p` para propriedades. |
| `--time`, `--partition`, `--account` | `walltime=...` em `-l`, fila em `-q`, GGA em `--project`. Tipos como `day`, `night`, `exotic` e `deploy` usam `-t`. |
| `squeue`, `sinfo`, `scontrol show job` | `oarstat -u`, `oarnodes -s`, `oarstat -f -j "$JOB_ID"` e Drawgantt/Monika. |
| `srun` para etapas e `scancel` | Use `oarsh`, o launcher MPI ou outro orquestrador compatível com os recursos alocados. `oardel "$JOB_ID"` encerra o próprio job. |

Fontes da sintaxe. [OAR 2.5](https://oar.imag.fr/docs/2.5/user/quickstart.html) · [Getting Started](https://www.grid5000.fr/w/Getting_Started) · [GPUs on Grid’5000](https://www.grid5000.fr/w/GPUs_on_Grid5000) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR)

### Consultas leves e leitura de alocação

Exemplos no frontend correspondente. Defina `JOB_ID` como o ID do job próprio ao consultar um job. O GET ilustrado usa a autenticação implícita do frontend já autenticado. Do exterior, use a sessão web nas ferramentas autenticadas. Faça consultas manuais ou espaçadas por job. A documentação desaconselha polling frequente de `oarstat` sem filtros, pois a consulta geral onera o banco. [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Getting_information_about_a_job) · [oarnodes](https://oar.imag.fr/docs/latest/user/commands/oarnodes.html) · [Status API](https://www.grid5000.fr/w/API_tutorial#Status_API)

```bash
oarnodes -s chicoree-1.lille.grid5000.fr     # Lille, estado dos recursos do host
oarstat -u                                # jobs do usuário no site
oarstat -s -j "$JOB_ID"                    # estado de um job, consulta enxuta
oarstat -f -j "$JOB_ID"                    # recursos, propriedades e detalhes de um job
oarwalltime "$JOB_ID"                      # consulta do estado de extensão, sem duração na chamada
usagepolicycheck -t                       # uso atual
usagepolicycheck -l --sites lille          # limites publicados pelo verificador para Lille
curl -fsS --max-time 10 https://api.grid5000.fr/stable/sites/lille/clusters/chicoree/status
```

OAR descreve `Alive`, `Absent`, `Absent/standby`, `Suspected` e `Dead`. `Absent` ocorre durante indisponibilidade temporária, como reboot. `Absent/standby` pode significar nó desligado e escalonável após ligar. `Suspected` indica falha sob tratamento e `Dead` indica recurso fora de uso. A janela de manutenção pode aparecer com `Dead` e propriedade `maintenance=YES`. No Status API, leia `hard`, `soft`, reservas e slots juntos. A previsão do Drawgantt pode mudar. [Estados dos recursos](https://www.grid5000.fr/w/Advanced_OAR#About_resources_states) · [Status](https://www.grid5000.fr/w/Status)

### Pedidos de recursos e jobs

O `-p` recebe expressão de propriedades OAR, com aspas simples internas para strings. `gpu_count` conta GPUs no nó, `gpu_mem` usa a unidade publicada como MB em OAR, `gpu_model` é uma string específica, `cpuarch` discrimina arquiteturas. Para selecionar o mesmo nó físico em todas as repetições, use `host` com FQDN. O alias `h100` aponta para H100 NVL e `h200nvl` para H200 NVL. O alias documentado `H200` aponta para GH200. Prefira `gpu_model` ou o host explícito quando essa distinção afeta o estudo. [Propriedades OAR](https://www.grid5000.fr/w/OAR_Properties) · [Aliases GPU](https://www.grid5000.fr/w/OAR_Syntax_simplification#GPUs)

| Camada de seleção | Exemplos | Implicação para o pedido |
|---|---|---|
| Fila e projeto | `-q default`, `-q abaca`, `--project=ufrgs` | Selecionam política, admissibilidade e contabilização. `type='default'` em um registro de recurso é a categoria computacional da linha, com significado distinto da fila. |
| Hardware | `cluster`, `host`, `cpuarch`, `gpu_model`, `gpu_count`, `gpu_mem`, `ib_rate`, `wattmeter` | Estas propriedades filtram o cadastro. Quantidade instalada e possibilidade de reserva no intervalo são verificações distintas. |
| Hierarquia | `host=1/gpu=2`, `host=1/core=8`, `cpuset`, `gpu`, `gpudevice` | `gpu` é o identificador de recurso no servidor OAR. `gpudevice` é identificador de dispositivo, e `cpuset` designa CPU lógica, com a primeira thread do núcleo segundo a página de propriedades. Dentro do job, verifique o conjunto real permitido e UUIDs. |
| Acesso a hardware atípico | propriedade `exotic=YES` e tipo `-t exotic` | O tipo de job inclui recursos atípicos na seleção. Combine com `-p` para impor o alvo. A propriedade descreve o recurso e o tipo sinaliza consentimento a possíveis diferenças de arquitetura ou ambiente. |
| Deployment e Abaca | `deploy=YES`, `-t deploy`, `production=YES`, `max_walltime` | `deploy=YES` indica capacidade. `-t deploy` pede o fluxo de imagem e acesso root. `max_walltime` documenta o teto do nó para produção, em segundos. `0` em `default` deixa a regra de janelas da plataforma aplicável. |
| Estado e recursos auxiliares | `maintenance`, `type='disk'`, `type='storage'`, subredes/KaVLAN | Estado muda com o tempo. Disco, storage e rede têm recursos próprios. O tipo `noop` é previsto, por exemplo, para reserva separada de disco onde oferecida. |

Fontes das propriedades. [OAR Properties](https://www.grid5000.fr/w/OAR_Properties) · [Seleção de recursos](https://www.grid5000.fr/w/Getting_Started#Selecting_specific_resources) · [Reserva de disco](https://www.grid5000.fr/w/Disk_reservation)

```bash
# Lille: teste funcional com 1 GPU e cota proporcional de CPU e RAM no host
oarsub --project=ufrgs -q default -I -l host=1/gpu=1,walltime=0:30:00 \
  -p "cluster = 'chuc' AND gpu_model = 'A100-SXM4-40GB'"

# Lille: 2 GPUs físicas do mesmo nó; o host pode continuar compartilhado
oarsub --project=ufrgs -q default -I -l host=1/gpu=2,walltime=0:45:00 \
  -p "cluster = 'chuc'"

# Lille: nó V100 fixo, usando todos os seus recursos de computação
oarsub --project=ufrgs -q default -I -l host=1,walltime=1:00:00 \
  -p "host = 'chifflot-7.lille.grid5000.fr'"

# Lille: nó H200 inteiro com seleção explícita de exótico
oarsub --project=ufrgs -q default -t exotic -I -l host=1,walltime=1:00:00 \
  -p "cluster = 'chicoree' AND gpu_model = 'H200 NVL'"

# Sophia: batch em dois nós H100; requer elegibilidade Abaca confirmada
oarsub --project=ufrgs -q abaca -p "cluster = 'musa'" \
  -l host=2,walltime=3:00:00 "./run-multinode.sh"

# Lille: execução batch limitada à próxima janela noturna disponível
oarsub --project=ufrgs -q default -t night -p "cluster = 'chuc'" \
  -l host=1,walltime=3:00:00 "./run-experiment.sh"

# Lille: batch diurno que deve caber na janela e na cota
oarsub --project=ufrgs -q default -t day -p "cluster = 'chuc'" \
  -l host=1,walltime=1:30:00 "./run-experiment.sh"
```

Em `gpu=1` num nó multi-GPU, OAR aloca a GPU física e uma fração proporcional de CPU e RAM do host. `nvidia-smi` normalmente lista as GPUs alocadas no ambiente padrão. `host=1/gpu=2` privilegia co-localizar duas placas, mas só `host=1` garante o host inteiro para analisar plataforma e pedir privilégios. A unidade usada para GPU no OAR documentado é a **placa física**. A capacidade MIG do fabricante exige configuração separada e a oferta de partições MIG por esse escalonador fica pendente. [GPUs on Grid’5000](https://www.grid5000.fr/w/GPUs_on_Grid5000#Reserving_GPUs) · [Propriedades OAR](https://www.grid5000.fr/w/OAR_Properties#Hierarchy) · [MIG da NVIDIA](https://docs.nvidia.com/datacenter/tesla/mig-user-guide/latest/supported-gpus.html)

Exemplo de script batch para a campanha futura. O diretório inicial deve conter o runner revisado. OAR chama o script uma vez no primeiro nó alocado em modo padrão. Nos tipos `deploy` e `cosystem`, o OAR executa o comando batch no frontend de submissão. Em `deploy`, orquestre a implantação ali e inicie a medição no nó já implantado. Para um estudo multinó, crie explicitamente os processos nos demais nós via launcher MPI ou `oarsh`. O site entrega código de saída e logs conforme o pedido. [Getting Started](https://www.grid5000.fr/w/Getting_Started#Reserving_resources_with_OAR:_the_basics) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Passive_and_interactive_job_modes) · [OAR quickstart](https://oar.imag.fr/docs/2.5/user/quickstart.html)

```bash
#!/bin/bash
#OAR -q default
#OAR --project=ufrgs
#OAR -p cluster='chuc'
#OAR -l host=1,walltime=1:00:00
#OAR -O OAR_%jobid%.out
#OAR -E OAR_%jobid%.err
set -euo pipefail
oarprint host
exec ./run-experiment.sh
```

Para submeter esse arquivo depois, use `chmod u+x ./job-oar.sh` e `oarsub -S ./job-oar.sh`. O tipo `day` encaixa jobs batch na janela diurna e remove o job que não coube até 19:00. `night` ajusta o job para noite ou fim de semana e pode reprogramá-lo nas próximas janelas por até sete dias. `night=noretry` encerra em erro se a primeira janela não comportar o job. As reservas antecipadas podem ter precedência sobre o reagendamento diário de `night`. Use a recomendação de 13 h 30 ou menos em noites comuns. [Tipos `day` e `night`](https://www.grid5000.fr/w/Advanced_OAR#Restricting_jobs_to_daytime_or_night/week-end_time)

### Reserva antecipada, acesso e encerramento

| Modalidade | Como o início é definido | Controle e implicações |
|---|---|---|
| Submissão sem `-r`, com script | O OAR escolhe quando cabem os recursos. Se houver capacidade, pode iniciar logo após o pedido. | A modalidade é batch. A exceção diurna de 1 h é calculada pelo tempo até o início real. |
| Interativo `-I` sem `-r` | O OAR escolhe o início e abre uma sessão quando há alocação. | A sessão trata do job. Em `deploy`, o shell inicial fica no frontend. |
| Reserva antecipada `-r` | O operador informa início civil no fuso do site. | O OAR verifica se o pedido cabe nesse horário. Em Bronze, aplique a antecedência e a contagem por site. Entre depois com `-C` ou use o comando especificado no pedido. |
| Abertura de sessão em job existente `-C` ou `oarsh` | Job já em execução e ID/recursos atribuídos. | Conecta à alocação existente. O tempo continua consumido pelo job. |

Fontes das modalidades. [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Batch_jobs_vs._advance_reservation_jobs) · [OAR quickstart](https://oar.imag.fr/docs/2.5/user/quickstart.html)

`-r` recebe data civil do site em Paris. Exemplo com `INICIO_PARIS` definido pelo operador após conferir fuso, agenda, antecedência e limites do grupo. A string `2026-11-18 19:10:00` serve de exemplo de formato e corresponde a 15:10 BRT nessa data. Use reserva antecipada sem `-I`. Pode haver comando batch no pedido ou entrada posterior por ID. Se houver falha de recursos ao iniciar, a documentação descreve que o OAR aguarda e, após cerca de 400 s, pode iniciar com menos recursos que o pedido. Valide a lista entregue e aborte o próprio job antes de medir se ele não cumprir o desenho. [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Batch_jobs_vs._advance_reservation_jobs) · [Política de uso](https://www.grid5000.fr/w/Grid5000:UsagePolicy)

```bash
oarsub --project=ufrgs -q default -r "$INICIO_PARIS" \
  -p "cluster = 'chuc'" -l host=1,walltime=2:00:00

# Depois de o próprio job entrar em execução, a partir do frontend do site
oarsub -C "$JOB_ID"
OAR_JOB_ID="$JOB_ID" oarsh "$NO_ALOCADO"

# Dentro da alocação padrão, oarprint evita duplicatas por núcleo
oarprint host
oarprint core -P host,cpuset
sort -u "$OAR_NODEFILE"

# Pedido de extensão de job em execução, dentro da política e sujeito a despacho
oarwalltime "$JOB_ID" +0:30:00
oarwalltime "$JOB_ID"                      # verificar deferimento total, parcial ou pendente

# Para encerrar antecipadamente o próprio job, depois de salvar os artefatos
oardel "$JOB_ID"
```

`oarsub -C` se conecta ao primeiro recurso do job em execução. Use `oarsh`/`oarcp` com alocação parcial e quando houver mais de um job no mesmo host. `ssh` direto ao nó padrão requer todos os núcleos ocupados por um único job seu. A lista `OAR_NODEFILE` pode repetir hosts por núcleo. Após `-I`, `exit` encerra o shell que mantém a alocação interativa. Depois de `-C` de uma reserva antecipada, confirme o estado, pois sair da conexão não equivale a encerrar a reserva. Encerre pelo ID quando terminar cedo. Pare seus coletores e processos, persista os resultados e confira o estado pelo frontend. O pedido de extensão pode ser negado ou concedido parcialmente. Continue planejando pelo fim vigente até confirmar a concessão. [Conexão aos nós](https://www.grid5000.fr/w/Advanced_OAR#Connection_to_the_job's_nodes) · [Mudança de walltime](https://www.grid5000.fr/w/Advanced_OAR#Changing_the_walltime_of_a_running_job_(oarwalltime)) · [oardel](https://oar.imag.fr/docs/2.5/user/commands/oardel.html)

**Extensão e expiração na prática.** `oarwalltime "$JOB_ID"` sem argumento de duração consulta o walltime atual, o que já foi concedido e o saldo pendente. O pedido com `+HH:MM:SS` só se aplica a job em execução. Um retorno de pedido registrado indica entrada para análise do escalonador. Confira novamente o walltime e o horário de fim e planeje pelo valor vigente. A regra de dispensa diurna nos 10 min finais continua aplicável e reservas subsequentes podem impedir a extensão. Para pedido ainda em espera, a documentação indica cancelar a própria submissão e fazer outra quando autorizado. No fim do walltime o OAR termina o job e seus processos. Fluxos interrompidos podem deixar logs incompletos e dados locais indisponíveis. Reserve tempo para checkpoints, restauração e cópia antes do fim. Consulte `oarstat -f -j "$JOB_ID"` para estado e código de saída e `oarstat -e -j "$JOB_ID"` para eventos. [oarwalltime](https://www.grid5000.fr/w/Advanced_OAR#Changing_the_walltime_of_a_running_job_(oarwalltime)) · [oarstat](https://manpages.debian.org/trixie/oar-user/oarstat.1.en.html) · [Walltime no OAR](https://oar.imag.fr/docs/2.5/user/quickstart.html)

## 7. Disponibilidade e histórico no DrawGantt e no OAR

### Abrir a vista certa

O `Status` é o índice oficial por site. *DrawGantt* apresenta a linha do tempo de recursos, incluindo trabalhos passados e atuais, reservas antecipadas e previsões para jobs em espera. *Monika* dá uma visão de estado presente, placement e filas. O [calendário de eventos e manutenção](https://www.grid5000.fr/status/) descreve incidentes. O [Stats5k](https://intranet.grid5000.fr/stats/) é a referência indicada para estatística agregada de uso, quando acessível. A Reference API mantém o inventário e a Status API consulta estados da instância OAR. [Status do Grid’5000](https://www.grid5000.fr/w/Status) · [Tutorial da API](https://www.grid5000.fr/w/API_tutorial#Status_API)

| Site e hardware de interesse | Vista a abrir com a conta |
|---|---|
| Lille `default`, V100/A100/H200 | [Lille nós](https://intranet.grid5000.fr/oar/Lille/drawgantt-svg/) · [Chicorée](https://intranet.grid5000.fr/oar/Lille/drawgantt-svg/?filter=chicoree%20only) · [Chuc](https://intranet.grid5000.fr/oar/Lille/drawgantt-svg/?filter=chuc%20only) · [Chifflot](https://intranet.grid5000.fr/oar/Lille/drawgantt-svg/?filter=chifflot%20only). Para V100, foque nas linhas `chifflot-7` e `chifflot-8`. |
| Lyon `default`, GH200/V100/A100 | [Lyon nós](https://intranet.grid5000.fr/oar/Lyon/drawgantt-svg/) · [Hydra](https://intranet.grid5000.fr/oar/Lyon/drawgantt-svg/?filter=hydra%20only). Em *Options*, selecione `gemini` ou `sirius` quando listar o cluster. |
| Nancy e Nantes `default`, A100 PCIe | [Nancy nós](https://intranet.grid5000.fr/oar/Nancy/drawgantt-svg/) para `grouille` · [Nantes nós](https://intranet.grid5000.fr/oar/Nantes/drawgantt-svg/) para `ecotaxe`. |
| Grenoble e Nancy Abaca, Blackwell e outros modelos | [Grenoble produção](https://intranet.grid5000.fr/oar/Grenoble/drawgantt-svg-prod/) para `vercors18` · [Nancy produção](https://intranet.grid5000.fr/oar/Nancy/drawgantt-svg-prod/) para `granite`, `grat` e `gratouille`. |
| Rennes e Sophia Abaca, H100 e demais modelos da seção 5 | [Rennes produção](https://intranet.grid5000.fr/oar/Rennes/drawgantt-svg-prod/) para `abacus27` e demais `abacus` relevantes · [Sophia produção](https://intranet.grid5000.fr/oar/Sophia/drawgantt-svg-prod/) para `musa` e `esterel` relevantes. |

O filtro `?filter=chicoree%20only` representa um nome disponibilizado na configuração da vista. Para outros clusters, comece no índice oficial e copie o filtro efetivamente oferecido em *Options*. Os links para Chicorée e Hydra reproduzem os das capturas. Ambos responderam **HTTP 401** fora da sessão autenticada. Status API e Explorer de permissões também exigiram autenticação nas URLs testadas. O catálogo público de hardware e o índice de eventos tiveram leituras anônimas. [Links oficiais de DrawGantt e Monika](https://www.grid5000.fr/w/Status#Resources_reservations_(OAR)_status)

### Ler uma linha do tempo

1. **Escolha fila, cluster, fuso e escala.** Use *Options* para ver filtros, agregação e fuso oferecidos. Em *set time*, confirme a referência temporal. *now* recentraliza o viewport. *forecast* amplia a janela para o futuro e inclui uma parte do histórico segundo a configuração. *reload* atualiza a visualização. Os botões de hora, dia e semana deslocam a janela. Essas são operações de visualização. [Changelog DrawGantt SVG](https://oar.imag.fr/oar_2.5.6) · [Fonte da interface](https://sources.debian.org/src/oar/2.6.1-1%2Bdeb13u1/sources/visualization_interfaces/DrawGantt-SVG/drawgantt.php.in/)
2. **Eixo e linhas.** O tempo está na horizontal. Cada linha representa o recurso base selecionado, como um host. Uma barra pode cobrir várias linhas do mesmo job. A linha vermelha marca o instante atual na implementação consultada. Para distinguir ocupação parcial de nó inteiro, confira a agregação e o número de recursos no detalhe do job. A visualização upstream pode desenhar recursos parciais em meia altura. [Renderizador DrawGantt SVG](https://sources.debian.org/src/oar/2.6.1-1%2Bdeb13u1/sources/visualization_interfaces/DrawGantt-SVG/drawgantt-svg.php.in/)
3. **Abra o detalhe da barra.** Leia ID, fila, tipos, projeto, início, parada, quantidade de recursos e estado. O renderizador consulta jobs alocados para passado/presente e entradas de previsão para o futuro. Uma barra futura pode ser uma reserva antecipada ou uma previsão para job em espera. A previsão pode se deslocar com novas submissões, falhas, reboot ou mudanças de walltime. As cores e padrões são configuráveis. No código de referência, `D` marca `deploy` e hachura azul marca `Absent`. Confirme na legenda ou no tooltip da instância antes de atribuir significado às cores. [Renderizador DrawGantt SVG](https://sources.debian.org/src/oar/2.6.1-1%2Bdeb13u1/sources/visualization_interfaces/DrawGantt-SVG/drawgantt-svg.php.in/) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Batch_jobs_vs._advance_reservation_jobs)
4. **Combine calendário, ocupação e elegibilidade.** Selecione candidatos no inventário e no Explorer. Busque um intervalo contínuo longo o suficiente em todos os hosts necessários. Confira manutenções, partições de walltime, cota, prioridade e tipo de job. Acrescente margem para inicialização, deployment, coleta e liberação. Em recursos de um nó, como Chicorée, um único conflito na linha pode inviabilizar um pedido de host inteiro. Uma faixa sem barra indica apenas o que a vista filtrada mostra naquele instante. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy) · [Production FAQ](https://www.grid5000.fr/w/Production:FAQ)

### Leituras das capturas e limites da inferência

**Verificada nas capturas.** Lille está filtrado em `chicoree` e exibe **uma linha, `chicoree-1`**. Lyon está filtrado em `hydra` e exibe **quatro linhas, `hydra-1` a `hydra-4`**. As duas capturas mostram barras coloridas que atravessam o marcador vermelho e se estendem pela parte futura do viewport. Hydra também mostra hachura no início da faixa. A implementação upstream tem padrões compatíveis com as marcas exibidas. A captura estática não traz os tooltips nem a configuração de agregação. Por isso, ficam pendentes os estados exatos de cada job, o sentido da hachura naquela instância, o fim verdadeiro das barras e a fração de GPUs reservada. [Lille filtrado](https://intranet.grid5000.fr/oar/Lille/drawgantt-svg/?filter=chicoree%20only) · [Lyon filtrado](https://intranet.grid5000.fr/oar/Lyon/drawgantt-svg/?filter=hydra%20only)

Os rótulos visíveis vão de **19:00 em 17/11/2026** a **00:30 em 18/11/2026**, com a faixa exibida estendendo-se além dos rótulos extremos. Com `Europe/Paris` selecionado, esses rótulos são **15:00 a 20:30 de 17/11 em São Paulo**, e 22:00 em Paris equivale a 18:00 em São Paulo. Confira o seletor de fuso antes de transcrever horas. A política continua ancorada em `Europe/Paris` quando a vista usa outro fuso. A captura permite estudar a interface e registrar uma observação histórica. Um planejamento futuro exige nova consulta. [Opções de fuso no upstream](https://sources.debian.org/src/oar/2.6.1-1%2Bdeb13u1/sources/visualization_interfaces/DrawGantt-SVG/drawgantt.php.in/) · [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy)

### Consulta pontual por CLI e API

Em uma sessão autenticada já aberta no **frontend do site**, `oarnodes -s` mostra estado, `oarnodes --sql` limita a leitura às linhas relevantes e `quota` consulta a conta. O bloco exemplifica leituras dentro do escopo documentado. Além da verificação pela sessão do titular, a autenticação automatizada desta revisão permaneceu indisponível, conforme seção 3. [oarnodes](https://oar.imag.fr/docs/latest/user/commands/oarnodes.html) · [Status API](https://www.grid5000.fr/w/API_tutorial#Status_API) · [Autenticação da API](https://www.grid5000.fr/w/API#Authentication)

```bash
# No frontend Lille, para consulta pontual futura
oarnodes -s chicoree-1.lille.grid5000.fr
oarnodes -J --sql "type='default' AND host='chicoree-1.lille.grid5000.fr'"
curl -fsS --max-time 10 https://api.grid5000.fr/stable/sites/lille/clusters/chicoree/status \
  | jq '.nodes | to_entries[] | {host: .key, estado: .value.hard, ocupacao: .value.soft,
                                livres: .value.free_slots, ocupados: .value.busy_slots,
                                liberaveis: .value.freeable_slots,
                                num_reservas: (.value.reservations | length)}'

# No frontend Lyon, para uma leitura pontual de Hydra
oarnodes -s hydra-1.lyon.grid5000.fr hydra-2.lyon.grid5000.fr \
  hydra-3.lyon.grid5000.fr hydra-4.lyon.grid5000.fr
```

`hard` descreve estado do nó e `soft` a ocupação no snapshot da API. `Alive` admite host ocupado. `Absent/standby` requer verificar possibilidade e tempo de wake-up. `Suspected`, `Dead` e manutenção impedem planejar como se o nó estivesse pronto. Os slots são unidades de recurso do OAR. Para disponibilidade de **uma GPU física**, cruze o SKU e a afinidade do inventário com a hierarquia `gpu`/`gpudevice`, ocupação simultânea dos recursos vinculados e, em uma alocação feita posteriormente, `nvidia-smi -L`. Uma contagem de slots livres em um host de quatro placas não indica quantas GPUs estão livres. [Status API](https://www.grid5000.fr/w/API_tutorial#Status_API) · [Propriedades OAR](https://www.grid5000.fr/w/OAR_Properties) · [Reserva de GPU](https://www.grid5000.fr/w/GPUs_on_Grid5000#Reserving_GPUs)

No exterior, use a conta na interface oficial ou TLS pela autenticação da API. O guia da API descreve também um túnel temporário pelo gateway, com o cliente na estação. Preserve a validação do certificado do nome oficial. Para scripts, limite o escopo, respeite o intervalo de consultas e guarde o timestamp do snapshot. Para acompanhar um job próprio, use `oarstat -s -j "$JOB_ID"`. [Autenticação](https://www.grid5000.fr/w/API#Authentication) · [Túnel](https://www.grid5000.fr/w/API#How_to_set_up_an_SSH_Tunnel) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR#Getting_information_about_a_job)

Exemplo futuro do túnel oficial, usando uma porta local livre e os fingerprints já verificados. No primeiro terminal local, execute `ssh -NT -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ExitOnForwardFailure=yes -L 127.0.0.1:3443:api.grid5000.fr:443 g5k`. No segundo, use o comando abaixo. `--connect-to` muda apenas o endereço da conexão e preserva o nome TLS de `api.grid5000.fr`. Ao concluir, use `Ctrl+C` no terminal do túnel. [Grid’5000 API](https://www.grid5000.fr/w/API#How_to_set_up_an_SSH_Tunnel) · [Manual curl](https://curl.se/docs/manpage.html#--connect-to)

```bash
# Segundo terminal local, com o túnel ativo e autenticado
curl -q --noproxy '*' -fsS --max-time 10 \
  --connect-to api.grid5000.fr:443:127.0.0.1:3443 \
  https://api.grid5000.fr/stable/sites/lille/clusters/chicoree/status
```

### História, espera e estimativa de janelas

Para poucos recursos, navegue para um intervalo passado no DrawGantt e filtre o cluster. Para um job próprio, consulte `oarstat -f -j "$JOB_ID"` e seus eventos. O `oarstat --gantt "INICIO,FIM"` oferece a visão da instância em intervalo explícito. Use intervalos curtos e faça a consulta apenas quando necessária. `oarstat -u --accounting "DATA_INICIO,DATA_FIM"` fornece consumo histórico do usuário quando a tabela contábil está atualizada. Para semanas/meses e tendências globais, prefira Stats5k ou a exportação oficial e evite varrer todos os jobs do frontend. Para taxa de ocupação, defina o denominador em nó-hora ou núcleo-hora e separe indisponibilidade técnica, reserva antecipada e consumo realizado. Dados de reservas descrevem alocação, enquanto utilização elétrica ou de GPU exige telemetria. [Manual oarstat](https://manpages.debian.org/trixie/oar-user/oarstat.1.en.html) · [Stats5k](https://intranet.grid5000.fr/stats/) · [Kwollect](https://www.grid5000.fr/w/Monitoring_Using_Kwollect)

Para uma campanha de 12 h, busque noites úteis com pelo menos 12 h contínuas e margem. Para 24–36 h em `default`, use o fim de semana ou uma janela de feriado admissível. Depois determine a data em que a reserva de Bronze entra nas próximas 24 h, ou use batch `night` com ciência de seu reagendamento. Filtre todos os nós que precisam estar livres ao mesmo tempo e confirme que capacidade, arquitetura e imagem entregues satisfazem o estudo. A aceitação continua sendo decidida pelo OAR no pedido real. [Política de uso](https://www.grid5000.fr/w/Grid5000:UsagePolicy) · [Tipos day e night](https://www.grid5000.fr/w/Advanced_OAR#Restricting_jobs_to_daytime_or_night/week-end_time)

## 8. Kadeploy e controle do ambiente

### Fluxo e privilégios

OAR concede os hosts e o tempo. Kadeploy implanta uma imagem de sistema no hardware físico dos hosts alocados. Peça **nó inteiro com `-t deploy`**, acrescente `-t exotic` após `deploy` se o hardware exigir, e use a fila do cluster. Os registros públicos consultados sinalizam `deploy: true` para os 67 nós da tabela. Esse atributo expressa capacidade do recurso. A admissão de um pedido e sua execução dependem de elegibilidade, disponibilidade, imagem, estado do nó e driver. A permissão comum de deployment documentada decorre de job `deploy` válido no nó apropriado. Root fica restrito ao nó da alocação. [Getting Started](https://www.grid5000.fr/w/Getting_Started#Deploying_a_system_on_nodes_with_Kadeploy) · [Advanced Kadeploy](https://www.grid5000.fr/w/Advanced_Kadeploy)

**Relatada informalmente.** Cristiano usa Kadeploy para controle experimental. O caminho adotado aqui usa uma **imagem oficial com versão fixada e seu kernel fornecido**, com alterações de runtime quando documentadas. Para estudos que só precisam de binários, flags, afinidade e telemetria, o ambiente padrão com nó inteiro já fornece um baseline. O ganho de Kadeploy é controlar a versão do sistema e ter root no nó experimental dentro da alocação. [CPU parameters](https://www.grid5000.fr/w/CPU_parameters) · [Advanced Kadeploy](https://www.grid5000.fr/w/Advanced_Kadeploy)

| Caminho | Quando usar | Privilégios e persistência |
|---|---|---|
| Ambiente padrão | Toolchain em módulos, binário preparado ou contêiner. Use para controlar software em espaço de usuário e observar o hardware. | OAR mantém a alocação e o isolamento. Um contêiner Apptainer com `--nv` usa a GPU e componentes do driver do host. Guarde digest e bibliotecas efetivamente carregadas. |
| Ambiente padrão com `sudo-g5k` | Alteração documentada de sistema ou instalação pequena no nó quando o desenho exige privilégio. | Só em nó inteiro, por nó, durante o job. O uso é registrado e pode acionar reinstalação ao fim. Reiniciar o nó padrão termina a reserva segundo o guia. |
| Imagem de referência implantada | Alterar kernel, driver, serviços do ambiente próprio ou configuração de sistema. | Root via SSH no nó implantado e possibilidade de reiniciar dentro da alocação. O walltime continua correndo durante deployment e reinícios. |
| Imagem própria | Revisões idênticas do sistema entre campanhas, com configuração e dependências versionadas. | Construa por receita Kameleon para reconstrução. A captura com `tgz-g5k` serve para arquivar o estado, com menor rastreabilidade se as mudanças manuais não forem registradas. O registro Kadeploy é por site e referencia os arquivos da imagem. |

Fontes dos caminhos. [Sudo-g5k](https://www.grid5000.fr/w/Sudo-g5k) · [Criação de ambientes](https://www.grid5000.fr/w/Environment_creation) · [Apptainer](https://www.grid5000.fr/w/Apptainer#Using_GPUs_in_Apptainer_containers)

### Imagens e versões de CUDA

| Alvo | Imagem e toolchain documentadas | Validação em uma futura alocação |
|---|---|---|
| V100, Volta `sm_70` | `debiannvlegacy13-std` no padrão dos candidatos com V100 e `debiannvlegacy13-big` para deploy x86_64. O guia documenta R580 proprietário, versão de exemplo `580.126.09`. CUDA Toolkit **12.9 ou anterior** para compilar código e usar bibliotecas com suporte a Volta. | Confirme o módulo do kernel, a versão do driver, o toolkit e a cobertura `sm_70` das bibliotecas e binários. CUDA 13 removeu compilação offline e suporte nas bibliotecas para essa arquitetura. R580 é o último ramo com suporte, segundo NVIDIA. |
| A100 `sm_80`, H100 NVL/H200 NVL `sm_90` | `debian13-std` e `debian13-big` com módulo aberto no guia, na mesma revisão de driver publicada. O compilador CUDA adicionou código nativo para Ampere `sm_80` em 11.0 e para Hopper `sm_90` em 11.8. Fixe um toolkit compatível com o SKU, driver e bibliotecas efetivos. | Verifique `nvcc --version`, versão do driver em `nvidia-smi`, disponibilidade de código nativo e execução correta. O campo CUDA do `nvidia-smi` indica o nível CUDA suportado pelo driver, enquanto `nvcc` identifica o toolkit carregado. |
| RTX PRO 6000 Blackwell `sm_120` | `debian13` no catálogo dos clusters. CUDA 12.8 introduziu suporte do compilador a `sm_120`. Confirme driver compatível e suporte explícito das bibliotecas e do binário para essa GPU. | Use um build da arquitetura correta e confira precisões e kernels selecionados. «Blackwell» inclui arquiteturas com alvos distintos. |
| GH200 `sm_90` e CPU AArch64 | Catálogo Kadeploy lista `ubuntugh2404-big` em AArch64. O anúncio de Hydra usa o nome antigo `ubuntugh2404-arm64-big` e pede kernel compatível, ≥6.6 no contexto do anúncio. | Confirme nome e revisão no site, kernel, driver aberto e toolchain nativa AArch64. Verifique suporte ao NVLink-C2C e o mapa de memória antes de comparar com x86_64. |

O catálogo público gerado em **06/11/2026** também lista Debian 11/12/13, Debian testing, Ubuntu 22.04 e 24.04, CentOS Stream 9, AlmaLinux 9 e variantes específicas como `ubuntu2404-rocm` e `debiannvopen11-big`. `-min` é uma base reduzida, `-nfs` inclui montagem de home e `-big` oferece ferramentas adicionais com integração Grid’5000. Confirme arquitetura e registro no site com `kaenv3`. Para módulos Guix/Lmod no ambiente padrão, o anúncio recomenda carregar `nvidia-driver-libs` para CUDA. O tutorial mostra `cuda-toolkit/12.9.1` e `cuda-toolkit/13.0.2` como exemplos do catálogo. Fixe os módulos disponíveis por versão e guarde seu manifesto em vez de depender do alias `latest`. [Catálogo Kadeploy](https://www.grid5000.fr/w/Advanced_Kadeploy#Search_an_environment) · [GPUs on Grid’5000](https://www.grid5000.fr/w/GPUs_on_Grid5000#About_NVidia_driver_and_CUDA_compatibility) · [Módulos](https://www.grid5000.fr/w/Modules) · [Comunicado Guix](https://www.grid5000.fr/w/News#Upcoming_changes_to_modules)

As notas de Debian 13 documentam `linux-cpupower` no lugar de `cpufrequtils`. Nas variantes padrão e `big` para NVIDIA, o módulo do kernel vem da imagem, e toolkit e bibliotecas são carregados via módulos. Confira `module avail cuda-toolkit`, `module avail nvidia-driver-libs` e `module avail gcc-toolchain` no ambiente do job. Use `module load gcc-toolchain cuda-toolkit nvidia-driver-libs` como forma documentada, substituindo os nomes pelas versões confirmadas para o estudo. Registre `module list`, `nvcc --version`, `gcc --version`, `uname -r`, `nvidia-smi` e versões efetivamente carregadas por cada biblioteca. As notas associam `debian13-std/big` a cgroups v1 para compatibilidade com o OAR então usado. Verifique as restrições de afinidade pelo processo em execução. [Release notes Trixie](https://www.grid5000.fr/w/Debian_13_Trixie_environments_release_notes) · [Manifestos Lmod](https://www.grid5000.fr/w/Modules)

Fontes do suporte a arquiteturas. [Compute capability NVIDIA](https://developer.nvidia.com/cuda/gpus) · [Lista de GPUs legadas](https://developer.nvidia.com/cuda-legacy-gpus) · [Matriz de toolkit, driver e arquitetura](https://docs.nvidia.com/datacenter/tesla/drivers/latest/cuda-toolkit-driver-and-architecture-matrix.html) · [CUDA 12.8](https://docs.nvidia.com/cuda/archive/12.8.0/cuda-toolkit-release-notes/index.html) · [CUDA 13 e fim de suporte Volta](https://developer.nvidia.com/blog/whats-new-and-important-in-cuda-toolkit-13-0/) · [Compatibilidade entre driver e CUDA](https://docs.nvidia.com/deploy/cuda-compatibility/minor-version-compatibility.html) · [Módulo aberto em GH200](https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/latest/platform-support.html)

### Exemplo de deployment

No frontend de Lille, confira o catálogo com `kaenv3 -l` e a descrição da imagem oficial com `kaenv3 -p debian13-big -u deploy`. Defina `KAENV_VERSION` com a versão de `debian13-big` confirmada no site. O shell após `oarsub -I -t deploy` pertence ao frontend. Embora esse shell carregue as variáveis do job, o trabalho pesado começa no nó implantado. Escolha uma imagem da tabela que corresponda ao alvo. [Lista e versões de ambientes](https://www.grid5000.fr/w/Advanced_Kadeploy#Search_an_environment) · [Reserva para deploy](https://www.grid5000.fr/w/Advanced_Kadeploy#Make_a_job_on_a_deployable_node)

```bash
# Etapa futura de reserva, no frontend Lille
oarsub --project=ufrgs -q default -t deploy -I \
  -l host=1,walltime=2:00:00 -p "cluster = 'chuc'"
```

Para um experimento com H200 em Lille, o pedido alternativo acrescenta `exotic` e seleciona o único host. Confira a janela e o orçamento da seção 4 antes de usar esse exemplo numa campanha.

```bash
# Etapa futura alternativa, no frontend Lille
oarsub --project=ufrgs -q default -t deploy -t exotic -I \
  -l host=1,walltime=2:00:00 -p "host = 'chicoree-1.lille.grid5000.fr'"
```

Escolha apenas um pedido por procedimento. Em Lyon, o equivalente para estudo de Grace Hopper mudaria o frontend, filtro e imagem para `hydra` e `ubuntugh2404-big`, após confirmar elegibilidade e versão. Para V100 em Lille, use `debiannvlegacy13-big` e o host V100 da seção 5. Em todos os casos, verifique o momento real de início e inclua deployment e coleta no walltime. [Lyon:Hardware](https://www.grid5000.fr/w/Lyon:Hardware#hydra) · [Lille:Hardware](https://www.grid5000.fr/w/Lille:Hardware) · [Advanced Kadeploy](https://www.grid5000.fr/w/Advanced_Kadeploy)

```bash
# No shell de submissão aberto pelo job deploy
cat "$OAR_FILE_NODES"
NO_ALOCADO="$(head -n 1 "$OAR_FILE_NODES")"
kadeploy3 debian13-big -u deploy --env-version "$KAENV_VERSION" -m "$NO_ALOCADO"

# Depois de Kadeploy declarar sucesso e da verificação da chave do host
ssh "root@$NO_ALOCADO"
```

Kadeploy usa a lista `OAR_FILE_NODES` por padrão quando o alvo é omitido. `-m` limita a operação a um host da alocação. No fluxo atual de imagens de referência, copia-se `~/.ssh/authorized_keys` do frontend para root. `-k` com arquivo **público** explicita a chave que autoriza o acesso. Uma reinstalação pode mudar a chave de host. Verifique a identidade do nó por meio do fluxo de deployment ou com o suporte antes de aceitá-la. Para uma imagem própria, `kadeploy3 -a ./meu-ambiente.yaml` implanta a descrição sem registro prévio dentro de um job `deploy`. Guarde descrição, checksum, versão, origem e postinstall. [Advanced Kadeploy](https://www.grid5000.fr/w/Advanced_Kadeploy#Deploy_a_reference_environment) · [Environment creation](https://www.grid5000.fr/w/Environment_creation) · [SSH](https://www.grid5000.fr/w/SSH)

Conte com tempo de implantação além do tempo medido. O tutorial menciona 5–10 min para o exemplo de referência e o guia avançado avisa que a volta ao padrão pode levar até 15 min após o fim. O operador restaura o ambiente padrão. Copie os resultados do disco local enquanto a alocação estiver ativa. A imagem experimentada e o conteúdo temporário são descartáveis para fins de planejamento. O home NFS e discos reserváveis têm ciclos de vida próprios. Evite alterações em partições de boot ou discos adicionais que não façam parte do desenho aprovado. [Getting Started](https://www.grid5000.fr/w/Getting_Started#Cleaning_up_after_your_reservation) · [Advanced Kadeploy](https://www.grid5000.fr/w/Advanced_Kadeploy)

### Fluxo automatizado pelo ReproHPC

**Implementado, sem teste de campo (DEC-062).** `reprohpc experiment deploy` roda o `kadeploy3` nos nós do job deploy verificado, instala o helper de controle com uma regra sudo limitada a ele e executa a pós-instalação do projeto, adaptada do script de um colega, antes de gravar o recibo. No nó implantado, `reprohpc experiment run --mode allocation --allocation-receipt` executa como usuário comum. No ambiente padrão, as escritas usam `sudo-g5k`. O procedimento completo está em [grid5000-smoke](../validations/grid5000-smoke/README.md).

### Matriz de controles

| Controle | Suporte técnico a verificar | Política e privilégio | Efeito científico |
|---|---|---|---|
| Governor, faixa CPUFreq, frequência pedida | `policy*/scaling_driver` e governors expostos. `performance`, HWP/CPPC e `userspace` têm semânticas diferentes. | **Documentado pelo Grid’5000 em runtime** com root no nó inteiro. Interfaces e frequências de cada alvo pendentes de leitura. | Reduz variação de resposta ao agendamento, com possíveis efeitos sobre potência e térmica. |
| Turbo/boost e perfis de energia da CPU | `intel_pstate/no_turbo` em Intel, `cpufreq/boost` quando global, `amd-pstate` com atributo por CPU quando exposto. EPP, EPB e CPPC dependem do driver. | **Documentado em runtime** para Turbo no guia da plataforma. Root. Caminhos específicos modernos documentados no kernel. BIOS exige exceção. | Modifica a frequência com poucos núcleos ativos e pode alterar comparações entre contagens de threads. |
| SMT/HT | Compare núcleos e threads, `smt/control`, `smt/active` e visibilidade dos siblings. CPU sem SMT ou estado bloqueado mantém pinning como alternativa. | **Documentado** via hotplug de CPU em runtime com root no nó inteiro. Disponibilidade por nó ainda pendente. | Reduz ou expõe competição por recursos compartilhados do núcleo. Pinning de uma thread por núcleo controla o processo. |
| C-states e outros perfis de CPU | `cpuidle` por CPU/estado e preferências `energy_performance_preference` se disponíveis. | **Documentado** ajuste de C-states em runtime com root. Preferências adicionais dependem do driver e escopo. | Altera latência de acordar, consumo em idle e temperatura inicial. |
| Afinidade CPU/NUMA/GPU e isolamento de processos próprios | Cgroup/cpuset, memória permitida, CPU próxima da GPU, UUID e topologia. | **Permitido** dentro da alocação, em espaço de usuário. Nó inteiro para isolamento de outros jobs. | Controla first touch, RAM/PCIe, concorrência e estabilidade de latências. |
| Clock de GPU e de VRAM | `--lock-gpu-clocks` documentado para Volta+, condicionado ao SKU. `--lock-memory-clocks-info` distingue runtime, deferred ou indisponível. | **Pendente** de confirmação de escrita por cluster/driver. Root no nó inteiro, somente na GPU alocada. | Reduz variação de DVFS. Monitore clock efetivo e razões de limitação. |
| GPU Boost, application clocks e P-states | Application clocks e auto boost legados são depreciados. P-state apresentado pelo driver é estado observado. | Configuração de boost/clocks **pendente** no Grid’5000 por alvo. Root se fornecida. | Um perfil fixo altera potência, latência de inicialização e desempenho sustentado. |
| Limite de potência e persistência GPU | Leia mínimo/máximo, escopo GPU/módulo, valor pedido/aplicado e suporte a persistência do driver. | Escrita **pendente** de autorização específica. Root. A fotografia do valor default não informa se a escrita é aceita. | Afeta throttling, tempo de execução e energia. Persistência do driver altera cold start. |
| Driver, CUDA, bibliotecas, compilador e SO | Imagem e arquitetura corretas, compatibilidade entre driver, CUDA e compute capability, ABI e flags do compilador. | **Documentado** usar imagem de referência e, quando necessário, customizar driver na imagem implantada. Módulos e compilação da aplicação usam conta comum. | Controla kernels escolhidos, JIT, algoritmos de bibliotecas, runtimes e diferenças numéricas. |
| BIOS, BMC/IPMI, firmware, proteções térmicas | Configuração global da plataforma, fora do controle de processo. | BIOS, BMC e flash **proibidos** sem permissão específica. Escritas de curvas de ventilador, resets de GPU, ECC/MIG persistente e desativação de proteções ficam fora deste fluxo e exigem instrução do operador. | Preserve proteções. Registre sensores e razões de throttling para interpretação dos dados. |

As escritas de CPU abaixo implementam mecanismos publicados pelo Grid’5000 e pelo Linux. A seção `CPU parameters` é de 2023 e descreve gerações anteriores também. A matriz atual separa o mecanismo documentado da confirmação no cluster e kernel efetivamente alocados. No Debian 13, use `cpupower` em vez de copiar configurações de `cpufrequtils`. Para escritas de GPU cuja permissão ficou pendente, peça validação ao suporte com cluster, SKU, versão do driver, parâmetro, faixa, escopo e restauração propostos. [CPU parameters, revisão 100029](https://www.grid5000.fr/mediawiki/index.php?title=CPU_parameters&oldid=100029) · [CPUFreq](https://docs.kernel.org/admin-guide/pm/cpufreq.html) · [Intel P-state](https://docs.kernel.org/admin-guide/pm/intel_pstate.html) · [AMD P-state](https://docs.kernel.org/admin-guide/pm/amd-pstate.html) · [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html)

### Sequência de controle em nó alocado

1. Confirme o job e a lista real de nós no shell de controle. Em sessão no nó, confirme `hostname -f`, versões e a lista de GPU visível. Guarde o identificador do job com a linha de base. Para ajustes globais, os exemplos pressupõem Bash no nó inteiro já implantado, root e tempo suficiente para restaurar e coletar.
2. Leia o estado original de cada interface e registre-o antes de modificar. Para CPU, inclua `online`, SMT, arquivos `policy*` e o driver. Para GPU, guarde `nvidia-smi -i "$GPU_UUID" -q` e os valores necessários à restauração. Escolha qual parâmetro é fator experimental antes da série. Registre erros e valores arredondados.
3. Aplique apenas o controle previsto, verifique seu efeito sob carga e interrompa a condição experimental se o hardware rejeitar a configuração. Execute como usuário comum a carga que dispensar privilégios. A execução do benchmark e a gravação de dados acontecem no nó.
4. Antes de sair, termine os processos próprios, restaure os valores originais pelo mesmo escopo, valide a restauração, preserve os registros e libere a alocação. Se estiver perto do fim, priorize checkpoints e coleta. Documente restauração incompleta e acione suporte para estado persistente inesperado. O retorno à imagem padrão é tratado pela plataforma. [Kadeploy](https://www.grid5000.fr/w/Advanced_Kadeploy) · [CPU parameters](https://www.grid5000.fr/w/CPU_parameters) · [NVIDIA Data Persistence](https://docs.nvidia.com/deploy/driver-persistence/latest/data-persistence.html)

### CPU em runtime sem mudar o kernel

**Leitura inicial.** Execute no nó da campanha futura. `cpupower frequency-info` mostra as capacidades reportadas para as CPUs consultadas. `policyN` pode abranger várias CPUs. Faça o mapeamento por `related_cpus` e registre cada política relevante. `scaling_cur_freq` pode ser a frequência pedida pelo driver em vez da real. Nos x86 que suportam os contadores, `turbostat` fornece `Bzy_MHz` durante ocupação e `Avg_MHz` incluindo o efeito de idle. Em Grace, use `cpuinfo_avg_freq` quando exposto e a metodologia do fabricante. A NVIDIA documenta imprecisão de `cpuinfo_cur_freq` nessa arquitetura. [CPUFreq](https://docs.kernel.org/admin-guide/pm/cpufreq.html) · [Manual turbostat](https://manpages.debian.org/trixie/linux-cpupower/turbostat.8.en.html) · [Grace Power and Thermals](https://docs.nvidia.com/dccpu/grace-perf-tuning-guide/power-thermals.html)

```bash
lscpu -e=CPU,CORE,SOCKET,NODE,ONLINE
cat /sys/devices/system/cpu/online
cpupower frequency-info
for policy in /sys/devices/system/cpu/cpufreq/policy*; do
  [ -d "$policy" ] || continue
  for field in related_cpus scaling_driver scaling_available_governors \
    scaling_governor scaling_min_freq scaling_max_freq scaling_cur_freq cpuinfo_avg_freq; do
    [ -r "$policy/$field" ] || continue
    printf '%s/%s ' "$policy" "$field"
    cat "$policy/$field"
  done
done

# Exemplo x86 com suporte à ferramenta, durante o intervalo de observação
turbostat --quiet --show CPU,Busy%,Bzy_MHz,Avg_MHz --interval 1 --num_iterations 5
```

**Governor e faixa.** Para uma política cujo governor `performance` está disponível, o `cpupower frequency-set -g performance` é o comando documentado. O exemplo abaixo expõe as escritas equivalentes da CPUFreq para uma política já escolhida, gravando kHz. Guarde os valores por política. `CPU_KHZ` vem da faixa e dos valores aceitos pelo driver e do protocolo do estudo. Para reduzir uma faixa, diminua antes o mínimo quando necessário. Para elevar o mínimo acima do máximo corrente, amplie antes o máximo. Essa ordem mantém o invariante mínimo ≤ máximo durante o ajuste e a restauração. [Grid’5000 P-States](https://www.grid5000.fr/w/CPU_parameters#Setting_up_P-States_using_root_privileges) · [CPUFreq](https://docs.kernel.org/admin-guide/pm/cpufreq.html) · [cpupower frequency-set](https://manpages.debian.org/trixie/linux-cpupower/cpupower-frequency-set.1.en.html)

```bash
# Exemplo futuro privilegiado. CPU_LOGICO e CPU_KHZ já verificados no nó.
: "${CPU_LOGICO:?defina uma CPU lógica do nó alocado}"
: "${CPU_KHZ:?defina uma frequência suportada em kHz}"
case "$CPU_LOGICO" in *[!0-9]*) exit 2 ;; esac
POLICY=$(readlink -f "/sys/devices/system/cpu/cpu$CPU_LOGICO/cpufreq") || exit
[ -d "$POLICY" ] && grep -qw performance "$POLICY/scaling_available_governors" || exit
gov_antes=$(cat "$POLICY/scaling_governor") || exit
min_antes=$(cat "$POLICY/scaling_min_freq") || exit
max_antes=$(cat "$POLICY/scaling_max_freq") || exit
speed_antes=
if [ "$gov_antes" = userspace ] && [ -r "$POLICY/scaling_setspeed" ]; then
  speed_antes=$(cat "$POLICY/scaling_setspeed") || exit
fi
printf '%s %s %s %s\n' "$POLICY" "$gov_antes" "$min_antes" "$max_antes"

ajusta_faixa_cpu() {
  local novo_min=$1 novo_max=$2 max_atual
  [[ $novo_min =~ ^[1-9][0-9]*$ && $novo_max =~ ^[1-9][0-9]*$ ]] || return 2
  (( novo_min <= novo_max )) || return 2
  max_atual=$(cat "$POLICY/scaling_max_freq") || return
  if (( novo_max > max_atual )); then
    printf '%s\n' "$novo_max" > "$POLICY/scaling_max_freq" || return
  fi
  printf '%s\n' "$novo_min" > "$POLICY/scaling_min_freq" || return
  printf '%s\n' "$novo_max" > "$POLICY/scaling_max_freq"
}

# Use a faixa de um único alvo somente quando prevista para a fase medida
if printf '%s\n' performance > "$POLICY/scaling_governor" &&
   ajusta_faixa_cpu "$CPU_KHZ" "$CPU_KHZ"; then
  cat "$POLICY/scaling_governor" "$POLICY/scaling_min_freq" "$POLICY/scaling_max_freq"
else
  printf '%s\n' 'Ajuste incompleto. Use o bloco de restauração antes de medir.' >&2
fi
```

```bash
# Restauração futura na mesma alocação, inclusive se o ajuste anterior falhar em parte
ajusta_faixa_cpu "$min_antes" "$max_antes"
printf '%s\n' "$gov_antes" > "$POLICY/scaling_governor"
if [[ $speed_antes =~ ^[1-9][0-9]*$ ]]; then
  printf '%s\n' "$speed_antes" > "$POLICY/scaling_setspeed"
fi
cat "$POLICY/scaling_governor" "$POLICY/scaling_min_freq" "$POLICY/scaling_max_freq"
```

Guarde também `scaling_setspeed` quando o governor original for `userspace` e o driver fornecer um valor restaurável. Uma alternativa no driver que implementa `userspace` é `cpupower -c "$CPU_LOGICO" frequency-set -g userspace` seguido de `cpupower -c "$CPU_LOGICO" frequency-set -f "$CPU_KHZ"`. Use `-f` em chamada própria. Restaure a frequência pedida original, quando aplicável, e confira a leitura de volta. Se o driver arredondar valores ou o clock medido divergir, registre o pedido, o valor efetivo e a distribuição sob carga. Térmica, potência e limites de plataforma ainda atuam. [CPUFreq](https://docs.kernel.org/admin-guide/pm/cpufreq.html) · [cpupower](https://manpages.debian.org/trixie/linux-cpupower/cpupower-frequency-set.1.en.html)

**Turbo e SMT.** Escolha uma interface de boost conforme o driver real. Na interface Intel, `1` em `no_turbo` desabilita o turbo. Na interface `boost`, `0` desabilita. Use o caminho global somente quando ele representar as CPUs do estudo. O `amd-pstate` também documenta `cpuN/cpufreq/boost` por CPU quando exposto. Para SMT, a ABI Linux permite `off` e restauração do valor original em sistemas que oferecem controle reversível. Veja `lscpu -e` novamente após a troca. A lista de CPUs online pode mudar e pinning deve ser recalculado. Em `hydra`, a API inventaria 72 núcleos/72 threads por nó. Verifique `smt/active` e use o próprio mapeamento Grace. Em condições com SMT preservado, use uma CPU lógica por núcleo físico alocado para controlar o processo. [Turbo no Grid’5000](https://www.grid5000.fr/w/CPU_parameters#Enabling/Disabling_Turboboost) · [ABI SMT Linux](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/refs/tags/v6.12/Documentation/ABI/testing/sysfs-devices-system-cpu) · [AMD P-state](https://docs.kernel.org/admin-guide/pm/amd-pstate.html) · [Inventário Hydra](https://public-api.grid5000.fr/stable/sites/lyon/clusters/hydra/nodes.json)

```bash
# Futuro, root em nó inteiro implantado. Escolha só a interface real.
TURBO_CTL=/sys/devices/system/cpu/intel_pstate/no_turbo
turbo_off=1
# Para cpufreq/boost, use TURBO_CTL=/sys/devices/system/cpu/cpufreq/boost e turbo_off=0
[ -w "$TURBO_CTL" ] || exit
turbo_antes=$(cat "$TURBO_CTL") || exit
printf '%s\n' "$turbo_off" > "$TURBO_CTL"
cat "$TURBO_CTL"
```

```bash
# Restauração do controle de Turbo ao concluir essa condição futura
printf '%s\n' "$turbo_antes" > "$TURBO_CTL"
cat "$TURBO_CTL"
```

```bash
# SMT opcional. O exemplo pressupõe estado inicial on e layout online padrão.
SMT_CTL=/sys/devices/system/cpu/smt/control
smt_antes=$(cat "$SMT_CTL") || exit
online_antes=$(cat /sys/devices/system/cpu/online) || exit
[ "$smt_antes" = on ] && [ -w "$SMT_CTL" ] || exit
printf '%s\n' off > "$SMT_CTL"
cat "$SMT_CTL" /sys/devices/system/cpu/smt/active /sys/devices/system/cpu/online
```

```bash
# Restauração do SMT. Confira o layout online original.
printf '%s\n' "$smt_antes" > "$SMT_CTL"
cat "$SMT_CTL" /sys/devices/system/cpu/smt/active /sys/devices/system/cpu/online
test "$(cat /sys/devices/system/cpu/online)" = "$online_antes"
```

**C-states e EPP.** Escolha CPU e estado após ler `cpupower idle-info`, `stateN/name`, `latency` e `disable`. Para um estado específico e reversível, o Grid’5000 documenta gravar `1` em `/sys/devices/system/cpu/cpuN/cpuidle/stateN/disable` para desabilitá-lo. Leia antes o valor e restaure exatamente esse valor, inclusive se já estava desabilitado. Em drivers com `energy_performance_preference`, leia o perfil atual e selecione um valor de `energy_performance_available_preferences`. Trate o valor como preferência de energia aplicada pelo driver. Registre a residência nos estados de idle e a latência observada. Para estudo de aplicação com menor intervenção, mantenha os perfis padrão e iguale a condição inicial, o período de idle e a carga de aquecimento. [C-States no Grid’5000](https://www.grid5000.fr/w/CPU_parameters#Dynamic_Control_of_the_C-States_using_root_privilege_(recommended)) · [CPU Idle](https://docs.kernel.org/admin-guide/pm/cpuidle.html) · [AMD P-state](https://docs.kernel.org/admin-guide/pm/amd-pstate.html)

```bash
# Futuro, root. IDLE_CTL foi selecionado a partir do CPU e stateN verificados.
: "${IDLE_CTL:?defina o caminho sysfs exato do estado confirmado}"
idle_antes=$(cat "$IDLE_CTL") || exit
printf '%s\n' 1 > "$IDLE_CTL"
cat "$IDLE_CTL"
# Após a medição, restauração
printf '%s\n' "$idle_antes" > "$IDLE_CTL"
cat "$IDLE_CTL"
```

### GPU NVIDIA e restauração

Determine o UUID com `nvidia-smi -L`. Antes de escrever, confira driver, suporte, GPU/VRAM visíveis, clocks suportados, `power.limit`, modo de persistência, P-state e razões de limitação. O exemplo de leitura usa `GPU_UUID` de uma GPU **já alocada**. Os comandos de escrita descritos na tabela abaixo são referências do fabricante para uma campanha futura, condicionados à confirmação operacional do Grid’5000. Teste as flags na ajuda local do driver antes de depurar um erro de suporte. [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html) · [NVIDIA Data Persistence](https://docs.nvidia.com/deploy/driver-persistence/latest/data-persistence.html)

```bash
nvidia-smi -L
nvidia-smi -i "$GPU_UUID" -q -d POWER,CLOCK,PERFORMANCE,TEMPERATURE,SUPPORTED_CLOCKS
# Use esta consulta quando a opção estiver presente na versão do driver
nvidia-smi -i "$GPU_UUID" --lock-memory-clocks-info
```

| Parâmetro | Aplicação futura, com root e autorização confirmada | Verificação e restauração |
|---|---|---|
| Clock de GPU | `nvidia-smi -i "$GPU_UUID" --lock-gpu-clocks="$GPU_MHZ,$GPU_MHZ"`. Escolha valor aceito com base no SKU e limites. | Meça `clocks.sm` durante a carga e registre event reasons. Se o baseline era padrão, `nvidia-smi -i "$GPU_UUID" --reset-gpu-clocks`. Se havia lock anterior, reaplique os limites originais registrados pelo procedimento aprovado. |
| Clock de VRAM em runtime | Em GPU compatível, `nvidia-smi -i "$GPU_UUID" --lock-memory-clocks="$MEM_MHZ,$MEM_MHZ"`. Para Hopper, o manual orienta a variante deferred `--lock-memory-clocks-deferred`. | Leia `clocks.mem` e informe diferenças entre pedido e medição. Para baseline runtime padrão, `nvidia-smi -i "$GPU_UUID" --reset-memory-clocks`. Deferred requer reinicialização da GPU e sua restauração usa `--reset-memory-clocks-deferred` com a sequência de driver aprovada. O fluxo deste guia evita o ajuste deferred e reload até confirmação específica. |
| Application clocks e auto boost | Legado `--applications-clocks="$MEM_MHZ,$GPU_MHZ"` e `--auto-boost-default=0` válidos somente nas combinações anunciadas pelo driver. O exemplo `0` solicita modo desabilitado. O manual indica persistência e efeito após saírem os clientes pertinentes. | Leia application clocks e modo de boost se expostos. `--reset-applications-clocks` restaura clocks padrão, ou reaplique o par original conhecido. Restaure `--auto-boost-default` com o valor original observado. Para os alvos recentes, observe o boost e use lock de clock somente se confirmado. |
| Power limit | `nvidia-smi -i "$GPU_UUID" --power-limit="$GPU_PWR_W"` para escopo GPU quando suportado, dentro dos limites reportados. O driver diferencia teto pedido e limite imposto. Em GH200 confirme escopo e limites para o módulo. | Leia `nvidia-smi -i "$GPU_UUID" -q -d POWER` e confirme o limite representado na série. Restaure com `--power-limit="$GPU_PWR_ANTES_W"` no mesmo escopo. Um teto reduzido pode alterar tanto tempo quanto energia total. |
| Persistência | `nvidia-smi -i "$GPU_UUID" --persistence-mode=1` quando implementada e autorizada. O driver pode implementar via daemon já instalado ou via modo legado. | Consulte `nvidia-smi --query-gpu=uuid,persistence_mode --format=csv` e restaure `--persistence-mode="$GPU_PM_ANTES"` com `0` ou `1`. A persistência mantém a GPU inicializada entre clientes. O início da medição e o baseline térmico precisam especificar essa condição. |
| Estado, throttling e proteções | Observe P-state, clocks, temperaturas, potência e *clocks event reasons*. O modo de frequência resulta da carga, energia e temperatura. | Registre motivos de power cap e thermal slowdown quando expostos. Proteções continuam ativas. Para estudo sem lock, aqueça, contrabalanceie a ordem, meça as distribuições e reporte condições efetivas. |

As rotinas de reset de clock acima retornam o perfil padrão do driver. Valide que esse era o baseline ou conheça o ajuste anterior antes da medição. Estado de inicialização da GPU, estado da vida do driver e estado persistente da placa têm escopos diferentes. Por exemplo, power cap e application clocks podem voltar a valores padrão quando o driver desinicializa a placa. Algumas opções de ECC e modo da placa sobrevivem a boot. Um novo deploy ou reboot deve ter a condição validada por leitura. [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html) · [Persistência por ciclo](https://docs.nvidia.com/deploy/driver-persistence/latest/data-persistence.html) · [Persistence daemon](https://docs.nvidia.com/deploy/driver-persistence/latest/persistence-daemon.html)

### Afinidade, NUMA e software do processo

No nó, compare `lscpu -e` e `numactl --hardware` com `/proc/$$/status`. Use `Cpus_allowed_list` e `Mems_allowed_list` para aferir a alocação efetiva. Com NUMA, selecione CPUs e memória próximas ao acelerador ou à NIC conforme a hipótese. `nvidia-smi topo -m` mostra ligações GPU/GPU, CPU/memória e NICs visíveis, incluindo `NV#` para conexões NVLink na legenda da versão. A página de propriedades OAR descreve `cpuset` como a primeira thread do núcleo. A máscara efetiva no processo e os IDs do Linux são as referências para pinning. [Propriedades OAR](https://www.grid5000.fr/w/OAR_Properties#Hierarchy) · [Topologia em NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html) · [numactl](https://manpages.debian.org/trixie/numactl/numactl.8.en.html)

```bash
# Nó reservado e ambiente da aplicação, exemplo de execução futura
grep -E '^(Cpus_allowed_list|Mems_allowed_list):' "/proc/$$/status"
lscpu -e=CPU,CORE,SOCKET,NODE,ONLINE
numactl --hardware
nvidia-smi topo -m
nvidia-smi --query-gpu=uuid,pci.bus_id,name --format=csv

# CPU_LIST e MEM_NUMA já validados. GPU_UUID é o UUID alocado.
CUDA_VISIBLE_DEVICES="$GPU_UUID" \
OMP_NUM_THREADS="$THREADS" OMP_PLACES=cores OMP_PROC_BIND=close \
  numactl --physcpubind="$CPU_LIST" --membind="$MEM_NUMA" ./run-experiment.sh
```

`taskset -c "$CPU_LIST" comando` serve para afinidade CPU quando a política de memória padrão faz parte do desenho. `CUDA_VISIBLE_DEVICES` define a visibilidade e a ordem para a aplicação. O índice CUDA pode ser remapeado para zero mesmo quando o índice físico do host é outro. A configuração vale para processos filhos, termina com eles e pode ser alterada por runtimes MPI/OpenMP. Confira as threads com `taskset -a -p "$PID"` ou `/proc/$PID/task/*/status` durante uma validação futura. Use a mesma estratégia para first touch em todos os tratamentos. Registre modos de memória gerenciada e alocação de GPU em Grace Hopper separadamente. [taskset](https://manpages.debian.org/trixie/util-linux/taskset.1.en.html) · [Variáveis CUDA](https://docs.nvidia.com/cuda/cuda-programming-guide/05-appendices/environment-variables.html) · [OMP_PLACES](https://www.openmp.org/spec-html/5.1/openmpse62.html) · [OMP_PROC_BIND](https://www.openmp.org/spec-html/5.1/openmpse61.html)

## 9. Armazenamento, quotas e transferência

### Quotas observadas na conta

**Verificadas na captura autenticada de Homedir quotas.** O tamanho padrão informado é **25 GB por site**. Para cada home exibido, a barra indica **32,00 KB usados**, **25,00 GB de limite flexível** e **100,00 GB de limite rígido**. Os onze homes exibidos são Lyon, Lille, Nancy, Nantes, Rennes, Sophia, Louvain, Grenoble, Toulouse, Luxembourg e Strasbourg. A captura mostra **352,00 KB de uso global** e nenhuma extensão vigente na tabela. A última atualização aparece como `11/16/2026, 10:06:13 PM`, com fuso não exibido. Esses números são a observação do portal naquela atualização. A captura não dá valores para sites ausentes nem informa contagem de inodes. [Portal UMS](https://api.grid5000.fr/ui/account) · [Storage](https://www.grid5000.fr/w/Storage)

| Limite | Como usar no planejamento |
|---|---|
| **25 GB flexível por site** | A documentação define a faixa normal de uso de longo prazo. Pode haver uso temporário acima dela. Planeje hospedar o volume regular abaixo do limite flexível. Confira `grace` na saída da quota. O prazo específico da conta fica pendente. |
| **100 GB rígido por site, na captura** | Teto de escrita daquele home conforme o quadro. O servidor pode rejeitar novas alocações de espaço ao chegar ao limite. Trate o intervalo acima de 25 GB como folga temporária, conforme a política. |
| **Inodes** | O valor padrão publicado é **10 milhões de inodes**. Arquivos pequenos, diretórios e links consomem inodes mesmo com poucos bytes. Use `quota` para a contagem, limites e grace efetivos da linha NFS naquele site. |
| **Extensões de quota do home** | O guia publica até **200 GB por home** e até **400 GB por home** para pedidos com duração de no máximo um ano. Envie a justificativa pelo UMS numa tarefa futura autorizada. A concessão e a validade dependem do operador. Para grandes volumes compartilhados, verifique Group Storage. |

No frontend do site correspondente, `quota` é a leitura indicada pela documentação. Em saída típica, o primeiro grupo de `quota/limit/grace` trata de blocos, o segundo de arquivos/inodes. Confirme as unidades do comando ou use `quota -s` quando oferecido. `df -h -- "$HOME"` e `df -i -- "$HOME"` mostram capacidade e inodes do filesystem montado. Para limites pessoais, leia `quota`. Use consultas pontuais e evite varreduras de milhares de arquivos no frontend. Nesta revisão, a falta de acesso ao assinador SSH impediu leitura autenticada adicional dos inodes e de grace. [Storage, quota de home](https://www.grid5000.fr/w/Storage#/home) · [Manual quota](https://manpages.debian.org/trixie/quota/quota.1.en.html)

### Escopo, I/O e retenção

| Área | Escopo e acesso | Persistência, custo e uso indicado |
|---|---|---|
| Home NFS, `$HOME` | Um home por site. Frontend e nós do mesmo site compartilham esse home quando o ambiente integra NFS. | Longo prazo associado à conta. Conteúdo de Lille e Lyon é independente. Há quotas e contenção de NFS. Use para código, manifests e estágio de resultados. O operador informa que o armazenamento fornecido fica sem backup. |
| Group Storage NFS | A captura classifica `ufrgs` também como *Storage*. A lista dos espaços, seus servidores, quotas, ACL e expiração deve vir do gestor. | Espaço compartilhado conforme concessão. Caminho típico `/srv/storage/NOME@SERVIDOR_FQDN` em ambientes com autofs. A primeira leitura do caminho pode montar o filesystem. A ausência em `ls /srv/storage` antes da montagem é esperada. Respeite ACL e o plano de retenção do grupo. |
| Temporário local, `/tmp` do nó | Disco local da máquina de computação. Cada nó tem seu espaço e capacidade. | Vida útil esperada do job. Planeje como descartável. Ideal para datasets em leitura local, arquivos intermediários e logs da medição. Copie os artefatos enquanto o job está ativo. |
| Discos locais adicionais | Depende do cluster, montagem e configuração da alocação. Consulte inventário por nó. | Disco local comum vale pela alocação. Disco reservável pode durar até **14 dias** conforme a política, inclusive em reserva separada de disco onde oferecida. A reserva desse disco exige recursos e operação autorizada. |
| Discos reserváveis após o uso | A documentação requer root no contexto do nó alocado para montar e preparar o recurso bare metal. | O guia alerta que o conteúdo do disco reservado pode permanecer fisicamente após a reserva. Há risco de leitura futura. Preserve cópia, use proteção adequada para dados sensíveis e siga o procedimento de descarte aprovado para o dispositivo que você reservou. |
| `$HOME/public` e exportações | Compartilhamento via serviço web da plataforma com alcance descrito no Storage. | Use apenas para artefatos que podem ser compartilhados com o público autorizado. Resultados privados permanecem em diretório privado. Em ambientes sem auto-mount, Home e Group Storage podem exigir o Storage Manager. |

Fontes e autoridade de configuração. [Storage](https://www.grid5000.fr/w/Storage) · [Group Storage](https://www.grid5000.fr/w/Group_Storage) · [Storage Manager](https://www.grid5000.fr/w/Storage_Manager) · [Disk reservation](https://www.grid5000.fr/w/Disk_reservation) · [Condições de uso](https://www.grid5000.fr/w/Grid5000:General_Conditions_of_Use)

O caráter persistente do home e do Group Storage pressupõe acesso ativo e a vigência contratada. Confirme remoção e expiração com o gestor antes da campanha. Dados no nó ou no home seguem sob responsabilidade do titular e devem ter cópia externa verificada. Em `deploy`, teste o acesso NFS adequado e a identidade dona dos artefatos antes de depender do estágio. Evite produzir milhares de arquivos no caminho medido quando a hipótese é GPU. Se o experimento mede I/O, trate NFS/disco, cache, tamanho do lote e concorrência como fatores. Use espaço para temporários, checksums e eventual cópia parcial no destino. [Getting Started](https://www.grid5000.fr/w/Getting_Started) · [Storage](https://www.grid5000.fr/w/Storage) · [UMS e expiração](https://www.grid5000.fr/w/User_Management_Service_documentation)

### Workflow futuro de coleta e transferência

**1. Finalize a medição e prepare o estágio no nó.** O exemplo usa `SCRATCH_JOB` em disco local do nó e `RUN_ID` único com caracteres seguros. Verifique a quota do site e a capacidade local antes. Encerre os produtores, confira códigos de saída e reúna `manifest.json`, `results` e `logs`. Em multinó, empacote por host ou faça a coleta para um coordenador antes desse passo. Use a conta proprietária do home para evitar arquivos acessíveis apenas ao root implantado. Considere o pacote pronto quando `SHA256SUMS` estiver publicado. O nome `.partial` distingue uma escrita em curso. [Storage](https://www.grid5000.fr/w/Storage) · [Coreutils `sha256sum`](https://manpages.debian.org/trixie/coreutils/sha256sum.1.en.html)

```bash
# Somente no nó reservado, em campanha futura, após terminar os produtores de dados
set -euo pipefail
: "${RUN_ID:?defina um ID único para a execução}"
: "${SCRATCH_JOB:?defina o diretório local dessa execução}"
[[ $RUN_ID =~ ^[[:alnum:]][[:alnum:]_.-]*$ ]] || exit 2
stage="$HOME/g5k-results/$RUN_ID"
umask 077
mkdir -p -- "$HOME/g5k-results"
mkdir -- "$stage"
tar -C "$SCRATCH_JOB" -cf "$stage/artifact.tar.partial" -- manifest.json results logs
mv -- "$stage/artifact.tar.partial" "$stage/artifact.tar"
(
  cd -- "$stage"
  sha256sum -- artifact.tar > SHA256SUMS.partial
  mv -- SHA256SUMS.partial SHA256SUMS
)
```

**2. Transfira no computador local.** Use o frontend do site que contém o home. Para dois arquivos, `scp` com identidade explícita reaproveita as variáveis locais `g5k_login` e `g5k_key` da seção 3. Para diretório grande, `rsync` com opção de parcial é útil quando há uma identidade já acessível ao agente SSH **local**, ou uma configuração de frontend equivalente. A ferramenta inicia um processo de transferência no destino SSH. Faça a preparação pesada do pacote no nó reservado. Em conexão limitada, aproveite a retomada e, se necessário, controle a banda por `--bwlimit`. Arquivos já comprimidos economizam pouco com compressão adicional. [SSH e cópias](https://www.grid5000.fr/w/SSH#More_advanced_SSH_usage,_handling_files) · [scp](https://man.openbsd.org/scp) · [rsync](https://www.samba.org/ftp/rsync/rsync.html)

```bash
# Estação local, exemplo de uma campanha futura em Lille
: "${RUN_ID:?defina o mesmo ID da execução remota}"
[[ $RUN_ID =~ ^[[:alnum:]][[:alnum:]_.-]*$ ]] || exit 2
: "${g5k_login:?carregue o login local da seção 3}"
: "${g5k_key:?carregue a identidade local da seção 3}"
frontend=flille.lille.grid5000.fr
origem="$g5k_login@$frontend:g5k-results/$RUN_ID"
destino="$PWD/g5k-results/$RUN_ID"
mkdir -p -- "$destino"
```

Opção A, para o par de arquivos após verificar que `SHA256SUMS` foi publicado.

```bash
scp -J g5k -i "$g5k_key" -o IdentitiesOnly=yes -o ForwardAgent=no \
  "$origem/SHA256SUMS" "$origem/artifact.tar" "$destino/"
```

Opção B, alternativa para retomada. Use a identidade disponível ao agente SSH local e selecione os dois arquivos publicados.

```bash
rsync -av --partial-dir=.rsync-partial --info=progress2 \
  --include=SHA256SUMS --include=artifact.tar --exclude='*' \
  -e 'ssh -J g5k -o ForwardAgent=no' "$origem/" "$destino/"
```

Escolha A ou B. Se os resultados ainda estiverem no disco de um nó parcialmente alocado, use `oarcp` no contexto do job ou faça estágio pelo NFS compartilhado antes do fim. `scp` direto ao nó padrão segue a regra de alocação integral descrita na seção 6. Para datasets grandes, versione a origem por hash, faça estágio com antecedência apropriada e reutilize uma cópia autorizada do mesmo site em vez de recarregar repetidamente. Até confirmar a cópia, mantenha origem e destino identificáveis pelo mesmo `RUN_ID`. [Conexão e cópia no job](https://www.grid5000.fr/w/Advanced_OAR#Using_oarsh) · [Group Storage](https://www.grid5000.fr/w/Group_Storage)

**3. Valide a cópia e libere espaço no momento autorizado.** Na estação, rode `(cd -- "$destino" && sha256sum -c SHA256SUMS && tar -tf artifact.tar)`. Confira a lista de arquivos e a correspondência com o manifesto. Guarde uma cópia externa de acordo com o plano de dados. Só depois, numa manutenção futura autorizada, confira o caminho do estágio remoto, remova os arquivos daquela execução e use `rmdir` para retirar o diretório vazio. O bloco abaixo pede confirmação por arquivo. Se o checksum falhar, preserve a origem e retome a cópia. Discos reserváveis e diretórios de grupo seguem as regras de descarte e propriedade específicas. [Coreutils `sha256sum`](https://manpages.debian.org/trixie/coreutils/sha256sum.1.en.html) · [Disk reservation](https://www.grid5000.fr/w/Disk_reservation)

```bash
# Somente no frontend do site, em limpeza futura autorizada, após checksum local OK
: "${RUN_ID:?defina o ID da execução já validada localmente}"
[[ $RUN_ID =~ ^[[:alnum:]][[:alnum:]_.-]*$ ]] || exit 2
stage="$HOME/g5k-results/$RUN_ID"
ls -l -- "$stage/artifact.tar" "$stage/SHA256SUMS"
rm -i -- "$stage/artifact.tar" "$stage/SHA256SUMS"
rmdir -- "$stage"
quota
```

## 10. Protocolo de reprodutibilidade

### Obrigações da infraestrutura e requisitos deste protocolo

- **Da infraestrutura.** Execute as medições no recurso alocado, dentro do escopo do projeto, da fila e do walltime. Mantenha o frontend em tarefas leves. Respeite as regras de configuração e dados. Em publicações que usem resultados ou material da plataforma, reproduza o reconhecimento prescrito na política e inclua a publicação na coleção HAL com `GRID5000` no campo de colaboração. [Usage Policy](https://www.grid5000.fr/w/Grid5000:UsagePolicy#Acknowledging_Grid'5000_usage) · [Condições de uso](https://www.grid5000.fr/w/Grid5000:General_Conditions_of_Use)
- **Do desenho experimental.** Defina hipótese, unidade de análise, métrica e unidade de medida, configuração de referência, tamanho de entrada, precisão numérica, regra de parada e critérios de falha antes da campanha. Registre condições reais de cada amostra e valide a correção da saída. Reporte resultados, dispersão, incerteza, perdas e exclusões. Use alocações regulares e nó inteiro como baseline em estudos de desempenho absoluto e energia do nó. [Hoefler e Belli](https://doi.org/10.1145/2807591.2807644) · [Kalibera e Jones](https://kar.kent.ac.uk/33611/) · [Sinha et al.](https://doi.org/10.1109/SC41404.2022.00070)

### Recomendações metodológicas

1. **Defina a fronteira da medição.** Declare se o tempo cobre um kernel, H2D/D2H, coletivos, leitura de dados ou aplicação de ponta a ponta. Para medir trabalho CUDA em uma stream, use eventos nela e sincronize o evento final antes de ler o tempo. Para tempo no host, use relógio monotônico e sincronização CUDA compatível com o escopo. Para multinó, escolha uma métrica como tempo do rank crítico ou vazão global definida pelo protocolo. Registre se I/O, inicialização, autotuning e criação de contexto estão dentro do intervalo. [NVIDIA CUDA Best Practices](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/index.html#timing) · [Hoefler e Belli](https://doi.org/10.1145/2807591.2807644)
2. **Controle o posicionamento.** Confirme hosts, UUIDs das GPUs, afinidade e NUMA. Fixe ranks e threads do processo e das bibliotecas. Faça a primeira escrita da memória no domínio pretendido e mantenha política de páginas e memória *pinned* constante quando forem relevantes. Preserve a variante do dispositivo, o layout das ligações, a NIC escolhida, MTU, MPI/NCCL/UCX, tamanho de mensagens e mapeamento rank–GPU em comparações multinó. Registre SMT, uso de cache e concorrência interna. Rede compartilhada e ambiente térmico continuam fontes de variação mesmo com nó inteiro. [GPUs on Grid’5000](https://www.grid5000.fr/w/GPUs_on_Grid5000) · [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html) · [Hoefler e Belli](https://doi.org/10.1145/2807591.2807644)
3. **Defina estado inicial e warm-up.** Para desempenho estacionário, faça aquecimento com a mesma carga e separe as amostras de criação de contexto, compilação JIT, cache e autotuning. Fixe, após piloto, um número de iterações ou um critério de estabilidade de temperatura, potência e clocks aplicável a todas as condições. Para medir *cold start*, padronize o início do processo, a persistência da GPU e a condição de cache como parte da hipótese. Registre temperatura inicial e tempo de espera. Trocas de condição podem precisar de intervalo de equilíbrio térmico. [CUDA Best Practices](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/index.html) · [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html) · [Sinha et al.](https://doi.org/10.1109/SC41404.2022.00070)
4. **Organize o experimento em blocos.** Execute A/B pareados no mesmo bloco de nó, GPU, job e perfil térmico. Sorteie ou contrabalanceie a ordem A/B e B/A com seed registrada, e preserve critérios de reinicialização. Distribua as repetições em processos independentes, alocações e, quando a hipótese exigir generalização, em mais de um nó e GPU. Registre horário e ordem efetiva. Comparações entre arquiteturas devem explicitar mudanças de host, interconexão, arquitetura, memória e compilação. [Mytkowicz et al.](https://research.ibm.com/publications/producing-wrong-data-without-doing-anything-obviously-wrong) · [Hoefler e Belli](https://doi.org/10.1145/2807591.2807644)
5. **Modele a dependência das amostras.** Faça um piloto para estimar a variância por iteração, processo, GPU, host e alocação. Defina repetições e precisão de interesse com esses dados. Um laço de mil kernels continua sendo uma amostra aninhada no mesmo processo. Reporte média e desvio ou mediana e IQR conforme a distribuição, mais pontos brutos, `n` no nível independente e IC de 95% para o efeito. Em A/B pareado, compute a razão ou diferença por bloco e faça bootstrap dos blocos independentes, preservando o pareamento. Quando houver dependências por host, reamostre na unidade de generalização ou use modelo hierárquico apropriado. Para `chicoree-1`, delimite a inferência a GPUs e alocações desse host. Declare a convenção de speedup, por exemplo `tempo_base / tempo_variante`. [Kalibera e Jones](https://kar.kent.ac.uk/33611/) · [Hoefler e Belli](https://doi.org/10.1145/2807591.2807644) · [Variabilidade de GPUs em HPC](https://doi.org/10.1109/SC41404.2022.00070)
6. **Valide antes de agregar.** Compare a saída com referência e tolerâncias adequadas a FP64, FP32, TF32 ou precisão mista. Registre desempenho e erro numérico. Marque falha de hardware, OOM, GPU errada, job reduzido, interrupção, problemas de telemetria e perfil térmico fora da regra predefinida. Guarde falhas e justificativas junto dos dados brutos. Se throttling for um efeito do desenho, trate-o como observação e avalie sensibilidade em vez de removê-lo por conveniência. [Hoefler e Belli](https://doi.org/10.1145/2807591.2807644) · [Sinha et al.](https://doi.org/10.1109/SC41404.2022.00070)

### Telemetria e proveniência

No nó alocado, capture a topologia e versões uma vez antes da série. Use `nvidia-smi --help-query-gpu` para conferir campos aceitos pelo driver local. O exemplo abaixo pressupõe `numactl` e `nvcc` disponíveis no ambiente escolhido. Em um workflow, registre ausência de ferramenta ou campo, em vez de converter `N/A` em zero. Em `JANELA_SEGUNDOS`, use a duração planejada do coletor no próprio job. Ajuste a frequência para a escala temporal da métrica e teste o custo do coletor. [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html) · [Módulos Grid’5000](https://www.grid5000.fr/w/Modules)

```bash
# Somente no nó reservado, em campanha futura
date -u +'%FT%TZ'
uname -srmo
cat /etc/os-release
lscpu -e=CPU,CORE,SOCKET,NODE,ONLINE
numactl --hardware
grep -E '^(Cpus_allowed_list|Mems_allowed_list):' "/proc/$$/status"
nvidia-smi -L
nvidia-smi topo -m
nvidia-smi
nvidia-smi -q -d POWER,CLOCK,PERFORMANCE,TEMPERATURE,SUPPORTED_CLOCKS
nvcc --version
module list 2>&1

# Série temporal de exemplo, limitada à janela do coletor
TZ=UTC timeout "$JANELA_SEGUNDOS" nvidia-smi -l 1 --format=csv,nounits \
  --query-gpu=timestamp,uuid,pstate,temperature.gpu,power.draw,clocks.sm,clocks.mem,utilization.gpu \
  > gpu-telemetria.csv
```

Amostre temperatura, utilização, clocks de GPU e memória, potência e razões de limitação. Quando suportado, o contador NVML de energia fornece mJ acumulados desde o último reload do driver. Calcule a diferença entre leituras de uma mesma janela e converta para J. Com amostras de potência, integre sobre o tempo e reporte resolução, lacunas, tipo de média e sincronização. Separe energia do dispositivo de energia da tomada do nó. Em Kwollect, consulte métricas suportadas para o cluster e use o painel por job/tempo. Métricas sob demanda podem ser ativadas na submissão, por exemplo com `-t monitor='wattmetre_power_watt'` para wattímetro compatível. Após deployment, métricas Prometheus exigem ativação e ambiente adequado. BMC, PDU e wattímetro têm escopos e qualidade de amostragem diferentes. É preciso confirmar presença e funcionamento do sensor na campanha. [NVML](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceQueries.html) · [Kwollect](https://www.grid5000.fr/w/Monitoring_Using_Kwollect)

| Registro a persistir | Campos mínimos |
|---|---|
| Identidade da execução | ID da campanha e da repetição, GGA, site, fila, tipo, ID do job, hosts pedidos e entregues, início/fim UTC, janela planejada de Paris, walltime e estado final. |
| Plataforma | Cluster e versão da Reference API, CPU, SMT, cpuset, mapa NUMA/PCIe/NVLink/NIC, modelo, VRAM, GPU UUID, PCI BDF, modo MIG/ECC quando observável, clocks/políticas e telemetria. |
| Software | Commit e estado da árvore do código, hashes de binários, imagem e versão Kadeploy ou digest do contêiner, distribuição e kernel, driver, toolkit CUDA, compiladores, flags `sm_XX`, PTX/JIT, bibliotecas CUDA, versões e configurações MPI/NCCL/UCX, módulos resolvidos. |
| Entradas e método | Dataset, versão, licença, origem e SHA-256, preparação, parâmetros, precisão, métricas, seed de input e de aleatorização, warm-up, ordem, configuração do coletor, comandos e tolerâncias. |
| Dados e análise | Saídas brutas e códigos de saída, stdout/stderr, telemetria em UTC, indicação de falhas ou perdas, regra de exclusão, versão do código de análise, método de IC, tamanho amostral e checksums. |

Para reproduzir em outra arquitetura, reconstrua a partir do mesmo commit, receita e dados. Registre as adaptações exigidas por CPU, GPU, ABI e bibliotecas e reporte correção e desempenho para cada alvo. Uma única imagem de espaço de usuário não fixa a versão do driver do host. Mantenha o manifesto, os scripts, dados redistribuíveis e instruções de análise junto ao artefato, sem chaves, credenciais ou identificadores pessoais. [Política de artefatos da ACM](https://www.acm.org/publications/policies/artifact-review-and-badging-current) · [Environment creation](https://www.grid5000.fr/w/Environment_creation) · [Apptainer](https://www.grid5000.fr/w/Apptainer)

### Ajustes opcionais e condicionais

Governor, boost, perfis ou travas de clocks, power limits, idle e mudança de driver são condições adicionais quando fazem parte da hipótese e os pré-requisitos da seção 8 estão confirmados. Escolha um fator por vez ou um desenho fatorial explícito para estimar interações. Registre o estado anterior, o que foi efetivamente aplicado e o resultado da restauração. Se o ajuste estiver indisponível, use o perfil padrão, iguale o estado inicial, bloqueie por GPU/nó e monitore clocks efetivos. Um estudo com clocks travados e um estudo com boost de fábrica respondem a perguntas diferentes. Registre presença de MIG/MPS e concorrência própria quando relevantes à hipótese. [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html) · [CPUFreq](https://www.kernel.org/doc/html/latest/admin-guide/pm/cpufreq.html) · [Sinha et al.](https://doi.org/10.1109/SC41404.2022.00070)

## 11. Workflows operacionais futuros

| Etapa | Ambiente | Procedimento |
|---|---|---|
| 1. Preparar | Estação local | Registrar `ufrgs/Bronze` e associação ativa, revisão da política, cluster, hipótese, janela Paris, calendário francês, versão/digest, dados e custo esperado. Conferir fingerprints oficiais antes do primeiro SSH. |
| 2. Consultar | API pública e sessão pessoal | Atualizar inventário estático. Ler DrawGantt/Monika e os próprios jobs. Calcular cota de núcleo-hora, horizonte Bronze e quota de armazenamento. Marcar conflitos ou filas ainda pendentes. |
| 3. Reservar | Frontend do site | Enviar um pedido explícito de fila, projeto, propriedades e walltime. Para lotes longos em `default`, usar janela noturna/fim de semana. Anotar ID e confirmar status após a submissão. |
| 4. Validar alocação | Nó padrão ou shell `deploy` | Conferir lista efetiva de hosts e quantidade. Em `deploy`, o shell de submissão está no frontend. Preferir imagem de referência específica e só implantar hosts atribuídos. Validar sucesso por host, imagem e conexões. |
| 5. Preparar o nó | Nó alocado | Confirmar GPU, topologia, toolchain, permissões e capacidade. Capturar baseline, aplicar apenas controles previstos e conferir valores. Carregar versões fixadas. Fazer staging em disco local e validar entrada. |
| 6. Medir | Nó alocado | Executar piloto e plano em blocos, com pinning, warm-up e telemetria. Validar resultados numéricos, guardar checkpoints e registrar falhas. |
| 7. Restaurar e coletar | Nó alocado | Encerrar coletores, verificar restauração dos ajustes, empacotar sob a identidade correta e publicar estágio com SHA-256 enquanto a alocação segue ativa. Use `oarcp` para nó parcial se necessário. |
| 8. Liberar recursos | Shell do job e frontend | Liberar o job depois de confirmar o estágio durável. Encerre a sessão que mantém o job ou cancele o próprio ID quando terminar cedo. Confirme o estado final. Em `deploy` ou após `sudo-g5k`, conte com restauração do nó pelo operador. |
| 9. Transferir e liberar espaço | Estação local e home do site | Fazer a cópia externa, conferir SHA-256 e inventário do pacote e, quando autorizado, retirar apenas os artefatos redundantes da execução remota. |
| 10. Analisar | Estação local | Repetir a análise a partir dos dados brutos, publicar versões e condições e registrar reconhecimento/HAL quando aplicável. |

Para um agente de codificação no repositório de experimentos, o caminho de preparação deve gerar uma especificação do job e revisar os argumentos localmente. A submissão, extensão, deployment e cancelamento são operações distintas, disparadas apenas no contexto de uma futura tarefa que as autorize. O acompanhamento deve gravar o ID real, diferenciar `Waiting` de `Running`, confirmar recursos entregues e delimitar coleta e finalização pelo tempo restante. Um erro de admissão deve ser diagnosticado pela mensagem, pelo projeto e pelo estado antes de qualquer nova tentativa. [Getting Started](https://www.grid5000.fr/w/Getting_Started) · [Advanced OAR](https://www.grid5000.fr/w/Advanced_OAR) · [Advanced Kadeploy](https://www.grid5000.fr/w/Advanced_Kadeploy)

## 12. Checklists e troubleshooting

**Preparação**

- [ ] GGA ativo, expiração revisada, Bronze e fila confirmados. Prioridade Abaca por cluster verificada se usada.
- [ ] FQDN, variante da GPU, quantidade, NUMA e rede esperados registrados com a revisão do inventário.
- [ ] Feriados franceses, janela Paris, conversão para São Paulo, teto do nó, cota e margem de coleta conferidos.
- [ ] Imagem, toolchain, dependências, dados, seeds, métricas e tolerâncias fixados. Bytes, inodes e retenção do estágio avaliados.
- [ ] DrawGantt no fuso declarado, manutenção e mapa do recurso conferidos. Margem de implantação e cópia prevista no walltime.
- [ ] Hipótese, aquecimento, repetições independentes, método estatístico e procedimento de falhas revisados.

**Execução**

- [ ] Job em execução, hosts/GPUs e alocação reais conferidos. Shell de controle e nó de execução identificados.
- [ ] Ambiente e driver compatíveis, CPU/NUMA/GPU pinados conforme plano, telemetria e timestamps validados.
- [ ] Estado original registrado e controles aplicados verificados. Fatores indisponíveis marcados no manifesto.
- [ ] Blocos e ordem registrados, resultados numéricos checados e margem de walltime preservada.

**Validação e liberação**

- [ ] Dados brutos, falhas, metadados, telemetria, fontes e scripts de análise identificáveis por execução.
- [ ] Estado de CPU/GPU restaurado e verificado. Coletores parados, estágio confirmado e job liberado.
- [ ] Cópia fora da plataforma conferida por checksum. Liberação de espaço remoto feita de acordo com a retenção aprovada.
- [ ] Estimativas e IC obtidos a partir das unidades independentes. Conclusões delimitadas por equipamento, configuração e incerteza.

| Sintoma | Diagnóstico seguro |
|---|---|
| SSH para `g5k` não oferece shell | É o salto nacional. Selecione o frontend do site com `-J g5k`. Em falha de fingerprint, confira a publicação oficial e o suporte. |
| Projeto ausente, inválido ou fila rejeitada | Verifique associação e expiração no UMS, `--project` e fila explícita. Confira a prioridade no Explorer e a mensagem da regra de admissão. |
| Cluster visível, pedido em espera ou sem recursos | Compare Monika/Drawgantt, `exotic`, filtro `-p`, modelo, quantidade e menor teto entre nó e fila. `Alive` ainda pode indicar nó ocupado. |
| Jobs com `night` não iniciam | Veja previsão e walltime. Para noites comuns, planeje margem. `night=noretry` termina em erro se a janela selecionada não couber. |
| Extensão solicitada e fim próximo | Consulte `oarwalltime "$JOB_ID"` sem duração e finalize pelo fim vigente até confirmar o deferimento. Salve checkpoints com margem. |
| Faixa sem barra no DrawGantt | Confira filtro, fuso, fila, manutenção, slots vinculados à GPU e autoridade do grupo. Recarregue a vista antes de planejar. |
| Reserva antecipada inicia com menos hosts | Valide `oarprint host` ou a lista do job. Registre a ocorrência e libere o job se a alocação não servir ao desenho. |
| GPU esperada não aparece | Em reserva parcial, a lista visível reflete a alocação. Em nó inteiro, confira SKU, driver, módulos, toolkit e estado do nó. Em Hydra, confira a imagem AArch64 apropriada. |
| Volta não compila em CUDA recente | Confirme `sm_70` no toolkit, nas bibliotecas e no binário. Use CUDA até 12.9 e ramo de driver que preserve Volta. |
| Falha de Kadeploy ou senha solicitada | Confira `deploy`, arquitetura, nome, versão e alcance da distribuição da chave pública, além de rede e postinstall. Em ambientes antigos próprios, leia a nota do miniOS Debian 13 e das opções de formatação. Use suporte se o erro persistir. |
| Clocks variam ou comando de ajuste falha | Registre driver, limites e fatores de throttling. Preserve o perfil base e use observação, warm-up e bloqueio experimental. Confirme privilégios, suporte e configuração com o operador. |
| `Disk quota exceeded` com espaço no filesystem | Leia a quota pessoal de bytes e inodes. Confira grace, site e extensão aprovada. |
| Dados faltantes após término ou cópia incompleta | Planeje estágio NFS durante a alocação e checksum antes de liberar a origem. Para transferência interrompida, retome por rsync. Exporte Kwollect no intervalo de interesse, quando disponível. |

Fontes de diagnóstico. [FAQ](https://www.grid5000.fr/w/FAQ) · [Status](https://www.grid5000.fr/w/Status) · [Production FAQ](https://www.grid5000.fr/w/Production:FAQ) · [Kadeploy FAQ](https://www.grid5000.fr/w/Advanced_Kadeploy#FAQ) · [Support](https://www.grid5000.fr/w/Support)

## 13. Fontes e registro de evidências

As referências foram consultadas em **17/11/2026**, data local em São Paulo. Datas abaixo identificam revisões das fontes. Páginas geradas podem incorporar catálogos atualizados separadamente da revisão da página. Os links nas seções apontam para a evidência específica.

| Área | Fonte primária e rastreabilidade |
|---|---|
| Política e sanções | [Usage Policy, revisão 109471 de 15/10/2026](https://www.grid5000.fr/mediawiki/index.php?title=Grid5000:UsagePolicy&oldid=109471) · [User Charter, que leva à mesma política](https://www.grid5000.fr/w/Grid5000:UserCharter) · [Condições de uso](https://www.grid5000.fr/w/Grid5000:General_Conditions_of_Use) · [Comunicado de IA de 15/06/2026](https://www.grid5000.fr/w/News#Changes_to_VS_Code_and_AI_Extensions_Usage_on_Frontend) |
| Acesso e conta | [External access, revisão 109535 de 05/11/2026](https://www.grid5000.fr/mediawiki/index.php?title=External_access&oldid=109535) · [SSH, revisão 109526 de 29/10/2026](https://www.grid5000.fr/mediawiki/index.php?title=SSH&oldid=109526) · [Fingerprints](https://www.grid5000.fr/w/SSH_fingerprints) · [UMS](https://www.grid5000.fr/w/User_Management_Service_documentation) · [Get an account](https://www.grid5000.fr/w/Grid5000:Get_an_account) |
| Escalonamento e deploy | [Getting Started, revisão 109525](https://www.grid5000.fr/mediawiki/index.php?title=Getting_Started&oldid=109525) · [Advanced OAR, revisão 105639](https://www.grid5000.fr/mediawiki/index.php?title=Advanced_OAR&oldid=105639) · [Abaca, revisão 107964](https://www.grid5000.fr/mediawiki/index.php?title=Production&oldid=107964) · [Advanced Kadeploy, revisão 109427](https://www.grid5000.fr/mediawiki/index.php?title=Advanced_Kadeploy&oldid=109427) |
| Armazenamento | [Storage, revisão 109348 de 22/09/2026](https://www.grid5000.fr/mediawiki/index.php?title=Storage&oldid=109348) · [Group Storage, revisão 108779](https://www.grid5000.fr/mediawiki/index.php?title=Group_Storage&oldid=108779) · [Disk reservation, revisão 107564](https://www.grid5000.fr/mediawiki/index.php?title=Disk_reservation&oldid=107564) |
| Controles em runtime | [CPU parameters, revisão 100029](https://www.grid5000.fr/mediawiki/index.php?title=CPU_parameters&oldid=100029) · [Trixie release notes](https://www.grid5000.fr/w/Debian_13_Trixie_environments_release_notes) · [Linux CPUFreq](https://docs.kernel.org/admin-guide/pm/cpufreq.html) · [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html) |
| DrawGantt | [Status oficial](https://www.grid5000.fr/w/Status) · [DrawGantt no upstream OAR](https://oar.imag.fr/oar_2.5.6) · [Código do renderizador distribuído pelo Debian](https://sources.debian.org/src/oar/2.6.1-1%2Bdeb13u1/sources/visualization_interfaces/DrawGantt-SVG/drawgantt-svg.php.in/) · [Status API](https://www.grid5000.fr/w/API_tutorial#Status_API) |
| Inventário e monitoramento | [Hardware, catálogo global de 09/10/2026, commit f8a96b1414](https://www.grid5000.fr/w/Hardware) · [Explorer público](https://public-api.grid5000.fr/explorer/inventory/) · [API e versionamento](https://www.grid5000.fr/w/API#Versioning) · [Status](https://www.grid5000.fr/w/Status) · [Kwollect](https://www.grid5000.fr/w/Monitoring_Using_Kwollect) |
| Evidência JSON de amostra | [Chicoree, b3af7012b8](https://public-api.grid5000.fr/stable/sites/lille/clusters/chicoree/nodes.json) · [Chuc, e3bd98e769](https://public-api.grid5000.fr/stable/sites/lille/clusters/chuc/nodes.json) · [Vercors18, f2c35b7567](https://public-api.grid5000.fr/stable/sites/grenoble/clusters/vercors18/nodes.json) · [Granite, 90488afc51](https://public-api.grid5000.fr/stable/sites/nancy/clusters/granite/nodes.json) · [Musa, fd71b124f6](https://public-api.grid5000.fr/stable/sites/sophia/clusters/musa/nodes.json) |

| Evidência de 17/11/2026 | Resultado e escopo |
|---|---|
| Sessão SSH compartilhada pelo titular | `ssh g5k` encontrou o gateway e recebeu a recusa de shell. `-J g5k` com identidade explícita abriu `flille`. Banner confirmou `ufrgs` e elegibilidade `default` em Lille. |
| Capturas *Groups* e *Affiliations* | Conta ativa. `ufrgs` Bronze, padrão, tipo *Granting Access, Storage*, expiração da associação em 16/12/2027. Vínculo acadêmico UFRGS/GPPD no Brasil. |
| Captura *Homedir quotas* | Quotas de bytes por home descritas na seção 9. Inodes, grace e concessão do Group Storage não aparecem na tela. |
| Capturas DrawGantt | Linhas de Chicorée e Hydra, filtros, rótulos de tempo e ocupação representada. Os limites da leitura estática estão na seção 7. |
| Estação e autenticação | `ssh -G g5k` revalidado. `known_hosts` contém gateway e Lille. O processo de ferramentas permanece sem agente SSH acessível para a identidade com passphrase. A sessão do titular foi aproveitada como evidência. A tentativa não interativa ao gateway pertence à apuração anterior. |
| HTTPS público | Recontagem de 28 clusters, 67 nós e 208 GPUs pelo JSON por nó. HTTP 401 nos DrawGantt de Chicorée e Hydra, no Status API de Chicorée e no Explorer de permissões em leituras anônimas. |
| Relatos de Cristiano | Uso de Kadeploy e durações aproximadas tratados como informações informais. Procedimentos e limites derivados das fontes oficiais nas seções 4 e 8. |

### Divergências com impacto operacional

| Tema | O que usar no planejamento |
|---|---|
| IA no frontend | A redação de junho de 2026 anunciava uma proibição futura. A política de outubro já estabelece a proibição. |
| Reservas antecipadas | A síntese no Advanced OAR fala em até duas por site. A tabela por nível da Usage Policy distingue uma para Bronze e duas para Silver/Gold. A dispensa de contagem para início iminente deve ser confirmada por grupo. |
| Acesso Abaca | A página de produção usa uma formulação geral condicionada à Usage Policy. A política vigente diz que o acesso depende do GGA. Valem os privilégios efetivos no Explorer autenticado ou informados pelo operador. |
| Nome de fila | Exemplos antigos usam `production`. O comunicado de março de 2025 registra a renomeação para `abaca` e compatibilidade do nome antigo à época. Os exemplos deste guia usam `abaca` e `default` explícitos. |
| Extensão Abaca | O Advanced OAR traz uma nota de indisponibilidade de extensão em `production` em Nancy. A página Abaca documenta a extensão como exceção para `p1`. A possibilidade efetiva depende da fila, cluster e autorização vigentes. |
| Limite noturno | O Advanced OAR menciona `13h59` na descrição e 14 h na nota. A política define 19:00–09:00 para uma noite comum. A recomendação operacional do guia é até 13 h 30. |
| GPUs Volta e Hopper | No Explorer, a tabela agregada agrupa uma V100 de Nancy como 32 GiB. O registro específico de `gratouille-1` mostra 16 GiB. A wiki global usa H200 para `hydra`, enquanto o site e o JSON mostram `GH200 480GB`. A tabela deste guia segue os registros por nó. |
| Imagens e versões | Hydra tem anúncio histórico com Debian 11 e nome antigo de imagem. A migração oficial de 2026 identifica Debian 13 no padrão. Confira o suporte em runtime. O texto do Advanced Kadeploy menciona `debian13-base`, enquanto o catálogo consultado e o exemplo de implantação listam `debian13-big`. `ubuntu2404-min` aparece com descrição inconsistente no catálogo. Confira a distribuição no descritor e após o boot. |
| Configuração de CPU | A wiki de 2023 contém exemplos com ambientes antigos. As notas Trixie indicam `linux-cpupower`. Leia o governor e o driver do nó antes de escolher um mecanismo. |
| Quota de home e storage | UMS distingue 25 GB flexíveis e 100 GB rígidos. *Storage* no grupo indica que o gestor pode informar espaços associados. O campo sozinho deixa pendentes cota, ACL e servidor. |
| Software CUDA | Alguns exemplos do tutorial usam Spack antigo e driver 470 em uma máquina histórica. Para o padrão recente, use o catálogo Guix/Lmod e a matriz CUDA do driver e do modelo efetivamente alocados. |

### Referências científicas primárias

- Hoefler, T. e Belli, R. *Scientific Benchmarking of Parallel Computing Systems*. SC15, 2015. Desenho, medição e apresentação estatística para sistemas paralelos. [DOI ACM](https://doi.org/10.1145/2807591.2807644) · [Texto dos autores](https://spcl.inf.ethz.ch/Teaching/2024-dphpc/hoefler-scientific-benchmarking.pdf)
- Kalibera, T. e Jones, R. E. *Rigorous Benchmarking in Reasonable Time*. ISMM, 2013. Repetições em múltiplos níveis e incerteza do efeito. [DOI ACM](https://doi.org/10.1145/2464157.2464160) · [Manuscrito corrigido](https://kar.kent.ac.uk/33611/)
- Mytkowicz, T., Diwan, A., Hauswirth, M. e Sweeney, P. F. *Producing Wrong Data Without Doing Anything Obviously Wrong!* ASPLOS, 2009. Viés de medição e randomização. [DOI ACM](https://doi.org/10.1145/1508244.1508275) · [IBM Research](https://research.ibm.com/publications/producing-wrong-data-without-doing-anything-obviously-wrong)
- Sinha, P., Guliani, A., Jain, R., Tran, B., Sinclair, M. D. e Venkataraman, S. *Not All GPUs Are Created Equal: Characterizing Variability in Large-Scale, Accelerator-Rich Systems*. SC22, 2022. Variabilidade de desempenho entre GPUs do mesmo SKU. [DOI IEEE](https://doi.org/10.1109/SC41404.2022.00070) · [Anais SC22](https://sc22.supercomputing.org/proceedings/tech_paper/tech_paper_pages/pap186.html)

## 14. Pendências e limitações

| Pendente | Procedimento seguro para resolver |
|---|---|
| Direito de uso Abaca, prioridade e regras por cluster | Consultar o Explorer autenticado e o suporte com `ufrgs`, cluster e fila. O nível Bronze e as condições gerais de reserva antecipada já estão documentados. Confirmar simultaneidade adicional e exclusões de contagem antes de depender delas. |
| Estado OAR ao vivo, acesso em outros sites, janela prevista e admissibilidade real | Usar Monika/DrawGantt ou GET oficial em sessão autenticada. Para consulta via frontend, primeiro confirmar host e identidade. Anotar data UTC, fila e cluster. A própria alocação só será verificada em um pedido futuro autorizado. |
| Permissibilidade de automação específica via SSH e regras adicionais de exóticos | Enviar ao suporte o destino, ferramenta executada localmente, comando, volume/frequência e expectativa de efeitos. Consultar a página Exotic com a conta. Em dúvida, usar as leituras públicas ou aguardar a resposta do operador. |
| Quota efetiva de inodes, grace e espaço de grupo | Rodar `quota` no próprio frontend já autenticado. Pedir ao gestor de `ufrgs` nome, servidor, ACL, quota e expiração do armazenamento associado. |
| Binários OAR/Kadeploy e imagens em sessão | Usar ajuda, catálogo e comandos de leitura documentados no site correspondente. O titular já validou o acesso SSH a Lille. A disponibilidade de um assinador para o processo de ferramentas segue pendente. |
| NUMA real, NVLink, NIC/RDMA, clocks, sensores e controles privilegiados | Validar por leitura em nó já alocado. Para escritas de GPU, obter confirmação do suporte antes de aplicar, informando cluster, SKU, driver, valor, escopo e restauração. |
| Calendário local e interpretação de feriados pelo scheduler | Consultar agenda do site e confirmar como `day`/`night` tratam feriados e fuso. Calcular início e fim como instantes distintos. |

Questões individuais de conta, autenticação e aprovação podem ser encaminhadas a `support-staff@lists.grid5000.fr`. A lista de usuários atende questões de experimentação de interesse coletivo. Nesta revisão, o agente usou leituras públicas, verificações locais, capturas autenticadas e a saída SSH de Lille compartilhada pelo titular. Os comandos com efeitos foram apenas documentados. Nenhum job, reserva, deployment, benchmark, transferência de dados de experimento, exclusão ou alteração remota foi executado. [Support](https://www.grid5000.fr/w/Support) · [Solicitações de uso especial](https://www.grid5000.fr/w/Grid5000:SpecialUsage)
