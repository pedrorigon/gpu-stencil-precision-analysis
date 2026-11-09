#!/usr/bin/env python3
"""Build the implementation report from verified post-analysis artifacts."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_text())


def number(x):
    return "—" if x is None else f"{x:.5g}"


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("root",type=Path);args=ap.parse_args()
    root=args.root.resolve()
    full={r["precision"]:r for r in load(root/"fletcher-248/records.json")}
    hot={r["precision"]:r for r in load(root/"hotspot-validation/records.json")}
    small={r["precision"]:r for r in load(root/"fletcher-validation/records.json")}
    sr=load(root/"sr-ensemble/ensemble_summary.json")
    out=["# Implementação e validação das estratégias de precisão — 09/11/2026", "",
         "A implementação corrige as divergências demonstradas na investigação, distingue armazenamento de computação e acrescenta caminhos computacionais próprios nos dois benchmarks. Os testes e dados abaixo são da RTX 3070 local (SM86). FP8 MMA foi compilado para SM89 e identificado no PTX, mas não foi executado nesta GPU.","",
         "O controle FP32 do HotSpot conserva a igualdade bit a bit com o Rodinia; o controle FP32 do Fletcher conserva a igualdade com o original preservado. O operador BF16 corrigido elimina a explosão numérica, mas BF16 ainda não atende à tolerância em todos os casos. Uma estratégia que termina a execução não é automaticamente uma solução aceitável.","",
         "## O que foi implementado", "",
         "- Correções de SR para probabilidades pequenas e subnormais, diferença Q32d em int64, faixa invariante FP8 no HotSpot, domínio explícito de Oz64 e operador BF16 consistente no Fletcher.",
         "- Contrato numérico versão 2 com armazenamento, operandos, produto, acumulação, modelo, conversões, kernel, backend e requisito de hardware; sementes de entrada, arredondamento e absorvedor separadas.",
         "- Computação FP16/BF16 adimensionalizada e SIMD, ponto fixo inteiro com produto largo, emulação lógica com arredondamento por operação e compensação temporal em FP16.",
         "- Kernels Tensor Core próprios: FP16/BF16 e FP8, decomposição BF16 para aproximar FP32, produtos INT8 com fatias e CRT, além do controle DP4A. Os caminhos convencionais continuam separados.",
         "- Escalas por bloco no estado do Fletcher, fusão de 2/4 passos no HotSpot, CUDA Graphs, exportação de q, diagnóstico antes da conversão do estado e coleta/análise reproduzíveis.","",
         "Arquitetura, princípios, limites, IDs e comandos: [documentação da implementação](../../docs/08-implementacao-precisao-v2.md). Decisão e autorização: [DEC-034](../../docs/06-decisoes-e-pendencias.md).", "",
         "## Fletcher: corrigir o operador elimina a explosão", "",
         "Caso completo: interior 248³, absorvedor de 16 células por face, 500 passos, dt = 0,001 s e espaçamento 12,5. Referência FP64 própria da campanha; erro avaliado no estado completo, separadamente em p e q.","",
         "| Estratégia | L2 relativo p | L2 relativo q | Erro máximo relativo p | Erro máximo relativo q | Critério em p e q |",
         "|---|---:|---:|---:|---:|---|"]
    for p in ("bf16legacy","bf16","fp16nd","tc16","bfp16tc16"):
        r=full[p];e,q=r["errors"]["p"],r["errors"]["q"]
        out.append(f"| {p} | {number(e['relative_l2_error'])} | {number(q['relative_l2_error'])} | {number(e['max_abs_error_rel_reference_max'])} | {number(q['max_abs_error_rel_reference_max'])} | {'atende' if e['criterion_pass'] and q['criterion_pass'] else 'falha'} |")
    out += ["", "O critério é erro máximo / máximo absoluto FP64 ≤ 0,1; o L2 é diagnóstico adicional. O BF16 legado tem soma dos pesos da segunda derivada positiva, +0,006195068359375. A forma por diferenças anula exatamente campos constantes. A ablação conserva fonte, modelo, armazenamento e condições do caso, expondo o efeito do operador. O ganho de estabilidade não elimina a quantização BF16 restante.","",
            "Comparações com a mesma escala de cores: referência, candidato e diferença absoluta. A diferença usa escala logarítmica; magenta indica não finitos.",""]
    for p in ("bf16legacy","bf16","fp16nd","tc16"):
        gifs=sorted((root/"fletcher-248").glob(f"*_{p}_248_*_p.gif"))
        if gifs:
            rel=gifs[0].relative_to(root);qrel=Path(str(rel).replace("_p.gif","_q.gif"))
            out += [f"**{p} — campo p e erro:**", "",f"![{p}, referência e erro]({rel})", "",f"[Comparação correspondente do campo q]({qrel}).",""]
    out += ["## HotSpot3D: faixa correta e estagnação são problemas diferentes", "",
            "Caso: 64³, 2.000 passos, entrada sintética de semente 1. Referência computacional FP64. O limite é erro máximo ≤ 0,001 K.","",
            "| Estratégia | Erro máximo (K) | L2 relativo | Critério |", "|---|---:|---:|---|"]
    for p in ("fp32","fp32d","fp32dt4","fp16c","fp16res","i32q24","tc16","tcbf16x9","tci8fp64","tci8crt","fp8e4m3s","fp8e5m2s","bf16"):
        e=hot[p]["errors"]["temperature"]
        out.append(f"| {p} | {number(e['max_abs_error'])} | {number(e['relative_l2_error'])} | {'atende' if e['criterion_pass'] else 'falha'} |")
    out += ["", "A faixa invariante corrige o limite que antes excluía a temperatura final, mas o FP8 absoluto continua incapaz de acumular incrementos menores que seu espaçamento. Nesta coleta, os dois FP8 absolutos tiveram todas as 524.288.000 atualizações arredondadas de volta ao valor armazenado, sem saturação antes da conversão. Isso distingue estagnação por resolução de uma faixa mal calculada.","",
            "No BF16 absoluto, o arredondamento ocorre durante os produtos e somas. Um ensaio uniforme em 320 K e potência 0,5 confirmou o ponto fixo 320 K, com igualdade CPU/GPU: a sequência de acumuladores é 316, 316, 316, 316, 316, 318, 320, 320, 320. O contador de perda na conversão final não detecta perdas que já ocorreram nessas operações internas. [Traço independente](hotspot-bf16-uniform-trace.json) e [execução GPU](hotspot-bf16-fixedpoint-gpu/result.json).", "",
            "A compensação temporal reduz a estagnação do FP16, mas o stencil continua quantizado; neste caso, o erro remanescente ainda excede a tolerância. Não foi substituído silenciosamente por um cálculo FP32.", ""]
    for p in ("fp8e4m3s","fp16res"):
        gif=next((root/"hotspot-validation").glob(f"*_{p}_64_*_temperature.gif"),None)
        if gif:out += [f"**{p}:**","",f"![Temperatura e erro de {p}]({gif.relative_to(root)})",""]
    out += ["## Alta precisão e Tensor Cores", "",
            "Os caminhos INT8 de fatias e CRT reproduziram os estados p/q do caso 64³ de 500 passos com erro L2 da ordem de 10⁻¹⁴. Eles mantêm reconstrução e epílogo FP64 nativos: são caminhos híbridos, não implementações integrais de IEEE FP64 apenas em INT8. A preparação extrai significandos em inteiros, os produtos parciais são INT8×INT8→INT32 e a reconstrução usa inteiros largos.","",
            "A decomposição BF16 em três componentes usa nove MMAs no Fletcher. No HotSpot, os pesos −2, 0 e 1 são exatos e seis produtos de componentes são nulos: a especialização executa três MMAs. Foram verificadas 8.192 equivalências bit a bit e a igualdade do estado completo 64³/2.000 passos com o caminho genérico anterior. [Verificação do estado completo](hotspot-optimized-equivalence/equivalence.json).", "",
            "Os ganhos publicados para GEMM não são transportados para esses stencils. O custo de preparação, empacotamento, leituras de halos, barreiras, reconstrução e epílogo faz parte dos caminhos avaliados. O backend é comprovado pela ISA emitida e pelos testes de matriz na GPU; desempenho exige a medição completa abaixo.","",
            "## Arredondamento estocástico", "",
            "Vinte sementes independentes por variante, preservando a mesma entrada e o mesmo problema. Cada semente produziu um hash de estado diferente. Os testes separados confirmaram determinismo com a mesma semente e invariância ao aquecimento.","",
            "| Variante | Campo | L2 mínimo | L2 mediano | L2 máximo | Réplicas que atendem ao erro máximo |", "|---|---|---:|---:|---:|---:|"]
    for p,s in sr.items():
        for field,e in s["fields"].items():out.append(f"| {p} | {field} | {number(e['l2_min'])} | {number(e['l2_median'])} | {number(e['l2_max'])} | {e['criterion_passes']}/{s['replicates']} |")
    out += ["", "SR não foi declarado superior ao arredondamento usual: há aumento de ruído e falhas de tolerância, sobretudo no Q12. As sementes são fatores explícitos, não tentativas escolhidas para exibir um resultado melhor.","",
            "## Desempenho medido", "",
            "Desenhos em blocos completos por réplica, ordem aleatorizada por código, 20 réplicas por combinação. As campanhas de validação, com GIFs e contadores, não fornecem tempos de desempenho. Os ensaios abaixo são locais, sem travar clocks ou desligar o ambiente gráfico; a NVML foi registrada e a presença de outros processos foi sinalizada. São evidências deste piloto, não substituem uma campanha controlada no PCAD.","",
            "A região GPU inclui os novos trabalhos dentro dos kernels. O total instrumentado inclui alocações, transferências, execução, construção de graphs e liberação, mas segue a convenção do projeto de medir a preparação do problema à parte. A coluna preparação + total acrescenta `model_build_s`/`input_prep_s`. A duração integral do processo, também preservada, inclui contexto, aquecimento e exportação dos estados.",""]
    for name,title in (("fletcher-benchmark","Fletcher — 500 passos"),("fletcher-advanced-benchmark","Fletcher — custo dos caminhos de precisão superior, 100 passos"),("hotspot-benchmark","HotSpot3D — 2.000 passos"),("hotspot-advanced-benchmark","HotSpot3D — custo dos caminhos de precisão superior, 500 passos")):
        path=root/name/"timing_summary.json"
        if not path.exists():continue
        rows=load(path)
        out += [f"### {title}","","| Estratégia | Interior | Graph | n | Mediana GPU (ms) | Intervalo bootstrap da mediana (ms) | Total instrumentado (ms) | Preparação + total (ms) | Concorrência detectada / desconhecida |", "|---|---:|---|---:|---:|---|---:|---:|---:|"]
        for r in sorted(rows,key=lambda r:(r["size"],r["precision"],r["graph"])):
            lo,hi=r.get("median_bootstrap_p025_s"),r.get("median_bootstrap_p975_s")
            interval="—" if lo is None else f"{lo*1000:.4g}–{hi*1000:.4g}"
            out.append(f"| {r['precision']} | {r['size']}³ | {r['graph']} | {r['n']} | {r['kernel_median_s']*1000:.5g} | {interval} | {r['total_median_s']*1000:.5g} | {r.get('setup_plus_instrumented_total_median_s',0)*1000:.5g} | {r['contaminated_runs']} / {r['unknown_contamination_runs']} |")
        out += ["",f"[Dados e erros de cada réplica]({name}/records.json), [tabela de tempos]({name}/timing_summary.csv). O bootstrap usa 5.000 reamostragens e semente fixa, sem exclusão automática de outliers. Não foi usado para declarar causalidade ou significância formal.",""]
    def timing(campaign,precision,size,graph="False"):
        return next(r for r in load(root/campaign/"timing_summary.json")
                    if r["precision"]==precision and r["size"]==size and r["graph"]==graph)
    f32=timing("fletcher-benchmark","fp32",128)
    f16=timing("fletcher-benchmark","fp16nd",128)
    ftc=timing("fletcher-benchmark","tc16",128)
    h64=timing("hotspot-benchmark","fp64",128)
    hd=timing("hotspot-benchmark","fp32d",128)
    hd2=timing("hotspot-benchmark","fp32dt2",128)
    hd4=timing("hotspot-benchmark","fp32dt4",128)
    hx9=timing("hotspot-advanced-benchmark","tcbf16x9",32,"True")
    ha64=timing("hotspot-advanced-benchmark","fp64",32,"True")
    had=timing("hotspot-advanced-benchmark","fp32d",32,"True")
    evidence=load(root/"cross-campaign-evidence.json")
    out += ["### Interpretação das medições", "",
            "As 1.440 execuções de desempenho terminaram sem falha. Não houve concorrência de computação detectada nas amostras disponíveis. Em 20 execuções curtas FP32 do Fletcher 32³, a NVML não amostrou a região medida: a concorrência foi marcada desconhecida e as linhas foram preservadas. O coletor também verificou a ausência de outro processo antes de cada execução; isso não substitui uma amostra dentro da região. Nenhuma dessas linhas foi removida das tabelas.","",
            f"No Fletcher 128³ sem graph, FP16 adimensionalizado teve mediana GPU de {f16['kernel_median_s']*1000:.2f} ms, contra {f32['kernel_median_s']*1000:.2f} ms do FP32: razão de medianas {f32['kernel_median_s']/f16['kernel_median_s']:.3f}×. Incluindo preparação e total instrumentado, a razão cai para {f32['setup_plus_instrumented_total_median_s']/f16['setup_plus_instrumented_total_median_s']:.3f}×. Ambos atendem ao critério em p e q; FP16 tem erro maior. Tensor FP16 também atende, mas seu tempo GPU é {ftc['kernel_median_s']/f32['kernel_median_s']:.2f}× o do FP32. Assim, a implementação tensorial atual não é a escolha de desempenho desse caso.","",
            f"No HotSpot 128³ sem graph, a forma FP32 delta atende a 0,001 K e teve {hd['kernel_median_s']*1000:.2f} ms de GPU, contra {h64['kernel_median_s']*1000:.2f} ms do FP64. A razão é {h64['kernel_median_s']/hd['kernel_median_s']:.3f}× na GPU e {h64['setup_plus_instrumented_total_median_s']/hd['setup_plus_instrumented_total_median_s']:.3f}× em preparação + total. FP32 absoluto é mais rápido, mas falha na tolerância; Tensor FP16 também falha. As fusões delta de dois e quatro passos preservam o estado do controle, porém custam respectivamente {hd2['kernel_median_s']/hd['kernel_median_s']:.2f}× e {hd4['kernel_median_s']/hd['kernel_median_s']:.2f}× seu tempo GPU. A implementação foi mantida como alternativa experimental, sem anunciá-la como aceleração.","",
            f"No HotSpot 32³/500 passos com graph, a decomposição BF16 especializada teve {hx9['kernel_median_s']*1000:.3f} ms, contra {ha64['kernel_median_s']*1000:.3f} ms do FP64 e {had['kernel_median_s']*1000:.3f} ms do FP32 delta. É um compromisso observado entre erro e custo, não uma substituição universal. Os caminhos INT8/CRT recuperam alta acurácia, mas foram mais lentos que FP64 nos casos avançados dos dois benchmarks. O custo extra não pode ser ignorado ao discutir emulação de precisão.","",
            "Essas razões são descritivas deste piloto. Não houve contadores de profiler para atribuir os custos a banda, ocupação ou conflitos de bancos. As estruturas implementadas têm preparação, halos, trabalho redundante e reconstrução; localizar o gargalo de hardware continua exigindo perfilamento autorizado e hardware de destino.","",
            "![Tempo e fidelidade em 128³](tempo-fidelidade-128.png)","",
            "O gráfico seleciona a menor mediana GPU observada entre graph ligado/desligado para cada estratégia; as opções completas estão nas tabelas. A linha vertical indica somente o tempo FP64: erro zero não foi substituído por um piso artificial no eixo logarítmico. No Fletcher, a ordenada considera o pior erro de p e q. Círculos atendem e cruzes falham. As barras são intervalos bootstrap descritivos da mediana.","",
            "![Comparação de CUDA Graphs](cuda-graphs-128.png)","",
            f"Foram conferidos {sum(v['pairs'] for v in evidence['graph_pairs'].values())} pares de estados completos com e sem graph, todos idênticos. No Fletcher o benchmark grava p; q é conferido nos testes funcionais de graph. Os ensaios adicionais 128³ e 32³ gravam p/q, e seus binários e hashes de p coincidem com todas as réplicas correspondentes de benchmark. [Evidência reproduzível](cross-campaign-evidence.json). Menor região GPU com graph não garante menor total, pois a construção tem custo.","",
            "## Cobertura numérica das variantes executadas", "",
            "As tabelas seguintes preservam também falhas de acurácia. São os casos de validação 64³: 500 passos no Fletcher e 2.000 no HotSpot. SR de uma semente não substitui o ensemble anterior. Contratos completos, inclusive operandos, produtos, acumulação e backend: [CSV de auditoria](strategy_contracts.csv).",""]
    contracts=[]
    for app,records in (("Fletcher",small),("HotSpot3D",hot)):
        out += [f"### {app}","", "| Variante | Erro máximo relativo p | Erro máximo relativo q | Critério p/q |" if app=="Fletcher" else "| Variante | Erro máximo (K) | L2 relativo | Critério |", "|---|---:|---:|---|"]
        for p,r in sorted(records.items()):
            es=r["errors"]
            if app=="Fletcher":
                out.append(f"| {p} | {number(es['p']['max_abs_error_rel_reference_max'])} | {number(es['q']['max_abs_error_rel_reference_max'])} | {'atende' if all(e['criterion_pass'] for e in es.values()) else 'falha'} |")
            else:
                e=es["temperature"]
                out.append(f"| {p} | {number(e['max_abs_error'])} | {number(e['relative_l2_error'])} | {'atende' if e['criterion_pass'] else 'falha'} |")
            contracts.append(dict(application=app,precision=p,**r["contract"]))
        out.append("")
    columns=list(dict.fromkeys(k for row in contracts for k in row))
    with (root/"strategy_contracts.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=columns);w.writeheader();w.writerows(contracts)
    out += ["## Testes e limites de validação", "",
            "- Oráculo independente de conversões: 649.208 verificações; ponto fixo: 804.810 verificações.",
            "- MMA nativa em FP16/BF16/INT8: 384 verificações; reconstrução e quantização inteira: 5.504 verificações; especialização HotSpot: 8.192 comparações bit a bit.",
            "- As novas estratégias passaram em 68 verificações com Compute Sanitizer (memcheck, initcheck, racecheck e synccheck), incluindo tiles parciais e contornos. A suíte também cobre os caminhos antigos.",
            "- Regressões contra os originais, física/contornos, cópia do último buffer, determinismo, aquecimento, sementes, igualdade de graphs e emissão de instruções MMA foram executadas. A regressão do controle FP32 detectada durante o desenvolvimento foi corrigida por especialização compilada do diagnóstico; as 50 verificações correspondentes passaram.",
            "- A execução local não valida FP8 MMA em SM89, FP4/FP6 nativos em Blackwell, portabilidade no PCAD ou speedup em RTX 4090/H100. Não há alegação de medições de contadores DRAM ou Tensor Core de um profiler nesta estação.", "",
            "## Reprodutibilidade e entrega", "",
            "Os dados originais e as campanhas anteriores foram preservados. Os novos desenhos, ordens, sementes, comandos, falhas, resultados, fontes, binários e hashes ficam nos diretórios `data/raw/precision-v2-*`. As campanhas de desempenho usam cópias congeladas dos executáveis; seus fontes estão em `sources.tar.gz`. Os fontes das quatro coletas iniciais foram preservados em [provenance](provenance/), reconstruídos e conferidos byte a byte contra os 127 hashes originais por campanha. Os manifestos e dados brutos dessas coletas não foram alterados.", "",
            "A análise verifica o manifesto bruto antes de calcular métricas e preserva cópias dos seus próprios fontes, versões de numpy/matplotlib/Pillow, sementes de bootstrap e manifestos dos derivados. GIFs de p e q usam referência da mesma campanha e os mesmos eixos/escalas. Nenhum ganho foi inferido somente da quantidade de bits.", "",
            "Documentação: [implementação](../../docs/08-implementacao-precisao-v2.md). Investigação e fontes primárias: [relatório técnico anterior](../../report/investigacao-precisao-2026-11-09/relatorio.md).",""]
    tests=root/"tests/summary.json"
    if tests.exists():
        summary=load(tests)
        out += [f"Suíte final conjunta: **{summary['passed']}/{summary['total']} testes passaram**, sem falhas. [Log completo](tests/test-final-all.log). Os logs anteriores, inclusive a regressão detectada e sua correção, foram preservados em `results/tmp/precision-implementation/`.",""]
    review=root/"tests/merge-review-summary.json"
    if review.exists():
        summary=load(review)
        out += ["## Revisão anterior à integração", "",
                "A revisão corrigiu os campos de produto e quantização do controle escalar `tc32control`: são operações FP32, sem MMA. Os kernels numéricos não mudaram; os registros originais das campanhas continuam preservados com os metadados que emitiram na coleta. A nova asserção verifica explicitamente esse contrato.","",
                f"Uma cópia limpa dos commits, sem alterações pendentes das outras frentes, compilou todos os alvos SM86 e passou em **{summary['passed']}/{summary['total']} testes**. A verificação integrada agora contém {summary['integrated_checks']} asserções. [Log da revisão](tests/merge-review-test.log), [recibo e identificação do código](tests/merge-review-summary.json).", "",
                "O pacote publicado preserva os bytes dos dados e fontes arquivados; `PUBLISHED.sha256` verifica o subconjunto versionado. Estados binários, executáveis e campanhas brutas permanecem no ambiente de coleta, conforme o README da publicação.", ""]
    (root/"relatorio-implementacao.md").write_text("\n".join(out))
    for name in ("precision_v2_report.py","precision_v2_figures.py","precision_v2_evidence.py"):
        (root/name).write_bytes(Path(__file__).with_name(name).read_bytes())
    with (root/"MANIFEST.sha256").open("w") as f:
        for p in sorted(root.rglob("*")):
            if p.is_file() and p!=root/"MANIFEST.sha256":
                h=hashlib.sha256()
                with p.open("rb") as stream:
                    for b in iter(lambda:stream.read(1024*1024),b""):h.update(b)
                f.write(f"{h.hexdigest()}  {p.relative_to(root)}\n")
    print(root/"relatorio-implementacao.md")


if __name__=="__main__":main()
