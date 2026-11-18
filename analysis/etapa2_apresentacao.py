#!/usr/bin/env python3
"""Apresentação da Etapa 2 baseada no pre_relatorio.pdf.

Gera pedidos de edição nativa e referências às figuras científicas reproduzíveis.
15 slides principais; comparações animadas intercaladas na seção de resultados.
Não escreve na rede. Uso: python3 analysis/etapa2_apresentacao.py <diretório de build>
"""
import json
import math
import hashlib
from pathlib import Path
from PIL import Image
import etapa2_google_slides as h

ROOT,OUT,M=h.ROOT,h.OUT,h.M
PDF=ROOT/'report/etapa2/pre_relatorio.pdf'
OLD=ROOT/'results/etapa2_slides/figures'
NEW=ROOT/'results/etapa2_slides/apresentacao'
SOURCES=ROOT/'results/tmp/etapa2-google-slides/prerelatorio'
NEW.mkdir(parents=True,exist_ok=True)
red,blue,orange,purple,ink,gray=h.RED,h.BLUE,h.ORANGE,h.PURPLE,h.INK,h.MUTED
t=h.text; mark=h.shape; rule=h.line

# Scientific panel crops from the rendered, selected source figures of the PDF.
# Crop only panel interiors/borders, keeping their aspect ratio and shared scales.
field=Image.open(SOURCES/'propagation_field_xz_plane_selected_strategies_fl_tti_c248_a16_t0_5_t0_40.png').convert('RGB')
diff=Image.open(SOURCES/'propagation_difference_xz_plane_selected_strategies_fl_tti_c248_a16_t0_5_t0_40.png').convert('RGB')
selection=[0,2,3,4,5,7]
panel=154;gap=8
montage=Image.new('RGB',(6*panel+5*gap,2*panel+gap),'white')
for j,k in enumerate(selection):
    x=5+160*k
    montage.paste(field.crop((x,115,x+panel,115+panel)),(j*(panel+gap),0))
    montage.paste(diff.crop((x,122,x+panel,122+panel)),(j*(panel+gap),panel+gap))
montage.save(NEW/'campo_e_diferenca.png')
cover=Image.new('RGB',(4*panel+3*gap,panel),'white')
for j,k in enumerate([0,3,5,7]):
    x=5+160*k;cover.paste(field.crop((x,115,x+panel,115+panel)),(j*(panel+gap),0))
cover.save(NEW/'campos_capa.png')
field.crop((425,8,856,88)).save(NEW/'escala_campo.png')
diff.crop((425,5,856,88)).save(NEW/'escala_diferenca.png')


def start(n,title,sub='',figures='',note=''):
    sources=['report/etapa2/pre_relatorio.pdf','analysis/etapa2_analise.ipynb']
    if figures:sources.append(figures)
    h.slide(n,title,sub,sources,
            f"Base principal: pré-relatório da Etapa 2 (PDF gerado em 09/11/2026, 02:21). {note}\n"
            "Os números vêm das tabelas e macros do mesmo caderno do pré-relatório. FP64 é referência computacional. "
            "As limitações que mudam a leitura estão indicadas junto ao resultado; não há novas medições nesta edição.")


def fig(path,y=83,maxh=266,x=27,maxw=666):
    im=Image.open(path);w=min(maxw,maxh*im.width/im.height);hh=w*im.height/im.width
    h.image_asset(path,x+(maxw-w)/2,y,w,hh)


def takeaway(s,color=red,y=352,size=16):
    t(27,y,660,38,s,size,color,True)


def micro(s,y=387):t(27,y,625,15,s,9,gray)


start(1,'Precisão numérica em stencils 3D','Etapa 2 — Parcial · Peso 20 · INF01146 / PPGC–UFRGS',
      'Pré-relatório: resumo, introdução e Figuras 21–22',
      'Apresentação dos resultados já medidos em 6.254 execuções na RTX 4090, com 80 combinações de aplicação e estratégia. A capa usa quadros reais do Fletcher em t=0,40 s, na mesma escala de cores.')
t(27,105,660,63,'Quanto se ganha em desempenho\ne quanto custa em fidelidade numérica?',24,ink,True)
fig(NEW/'campos_capa.png',y=194,maxh=154)
for j,name in enumerate(['FP64','FP16 + Arm','E4M3 + Esc','BF16 uniforme']):
    t(27+j*168,168,160,25,name,13,gray,True,align='CENTER')
t(27,354,661,28,'Pedro Henrique Casarotto Rigon · Professor Lucas M. Schnorr',14)
micro('Campo medido do Fletcher · t = 0,40 s · comparação no mesmo instante e com a mesma escala')

start(2,'Experimentos realizados na RTX 4090','Ambiente controlado; desenho gerado por código; análise reproduzível',
      'Pré-relatório: Seção 3, Figuras 6, 8, 10 e 13; Tabela 1',
      'PCAD tupi5, i9-14900KF, 126 GiB, RTX4090 24564 MiB, L2 72 MiB, CUDA12.9/driver590.44.01, contêiner Nix. E1=600, E2=4054, E3=1600. E1 15 pares aplicação–estratégia, 2 cargas por aplicação, 20 repetições/célula, semente20261101. E2 fatorial estratégia×domínio, blocos de réplica, semente20261108; comparações apenas nos 28 domínios HotSpot3D e 14 Fletcher completos comuns, em duas réplicas completas no maior domínio. E3 80 pares×20=1600, 248³, semente20261109. E1 2760 MHz/1000 ms; E2/E3 2535 MHz/200 ms. Não comparar tempos entre travas, salvo o teste de gargalo identificado. Memória10251 MHz observados. Total: alocação a liberação; eventos CUDA para kernels e cópias; NVML a cada20ms em thread. Nenhuma das 6254 execuções selecionadas contaminada; todas na trava. Código do design em research-logbook/artifacts/designs; runner Python registra sementes, ordem, hashes, ambiente e preserva tentativas. Coleta separada da análise Jupyter/R/tidyverse; números do texto gerados por macros; 6/6 verificações de integridade no caderno. Uso de IA do desenvolvimento: Claude Opus5.5 conforme o relatório, após decisões/validações do autor; Codex/OpenAI nesta edição visual, com PDFs, código, dados e figuras locais, sob a edição autorizada pelo usuário. Não substituir interpretação científica do autor por verificação automática.')
for x,big,cap,c in [(27,M['CtrlValid'],'execuções medidas',red),(258,'80','estratégias: 42 + 38',blue),(490,'20','réplicas por célula em 248³',orange)]:
    h.flat_metric(x,96,205,big,cap,c,35)
t(27,198,665,28,'tupi5 / PCAD · 24.564 MiB · L2 72 MiB · Nix / OCI · CUDA 12.9',16,ink,True)
for k,(a,b,c,col) in enumerate([('E1 · Referência','600 execuções','2 cargas por aplicação × 20 réplicas',blue),
                              ('E2 · Escala','4.054 execuções','N³: até 984³ e 536³; réplicas em blocos',red),
                              ('E3 · Repetibilidade','1.600 execuções','80 estratégias × 248³ × 20 réplicas',purple)]):
    x=27+k*226;t(x,244,215,28,a,17,col,True);t(x,277,215,25,b,16,ink,True);t(x,306,215,45,c,13)
micro('R gera o design · Python coleta · Jupyter/R interpreta · Git, hashes e Nix permitem refazer a análise',y=371)

start(3,'80 estratégias: formato e atualização','42 no HotSpot3D · 38 no Fletcher · armazenamento, cálculo e acumulação separados',
      'Pré-relatório: Seção 2 e Figura 5; catálogo de estratégias',
      'Matriz com as 80 combinações implementadas. Arm: estado reduzido, cálculo/acumulação em FP32. Inc: ΔT em FP32 antes do arredondamento da soma com T. SR: arredondamento estocástico com hash por célula/passo. Esc: escala estática. FP8/FP4 não são aritmética nativa escalar; 4–7 bits guardados em um byte. Ozaki e pares de FP32 são emulações distintas da referência FP64 nativa. As estratégias, tipos de entrada, coeficientes e modelo constam nos descritores do runner.')
fig(OLD/'strategies_matrix.png',y=90,maxh=280,x=25,maxw=365)
t(413,102,280,31,'Armazenamento ≠ cálculo',18,red,True)
for yy,a,b in [(158,'Arm','Estado reduzido; cálculo em FP32'),(215,'Inc','Incremento calculado em FP32'),(272,'SR','Arredondamento estocástico')]:
    t(413,yy,72,27,a,20,blue,True);t(485,yy-1,205,46,b,15)
micro('FP8/FP4: formatos de armazenamento com cálculo em FP32; sem uso de Tensor Cores',y=380)

start(4,'Reduzir a precisão muda o tempo de formas distintas','248³ · 20 execuções por estratégia · tempo total médio e speedup sobre FP64',
      'Pré-relatório: Figuras 14–15; speedup_all_strategies_two_domains.csv',
      'Tempos absolutos antes das razões. E3/2535MHz, sem excluir atípicos. HotSpot3D FP64 1,059s, FP32 0,555s, E4M3+Arm0,125s (8,50×). Fletcher FP64 12,55s, FP32 1,34s, FP16+Arm1,18s (10,62×). 36/41 estratégias reduzidas superam FP32 no HotSpot e10/37 no Fletcher. Seleção explícita de oito estratégias por aplicação; todas as demais na figura completa do relatório. Ganho de tempo ainda precisa ser lido junto ao erro.')
fig(OLD/'time_and_speedup_248.png',y=87,maxh=265)
takeaway('HotSpot3D: ganhos acompanham os bytes; Fletcher: maior ganho ao sair do FP64',size=15)

start(5,'HotSpot3D: memória; Fletcher FP64: cálculo','Banda efetiva, tráfego mínimo e teste de sensibilidade ao clock',
      'Pré-relatório: Seção 4.2 e Figura 16',
      'Banda efetiva=bytes mínimos por atualização×vazão de kernels, não contador de DRAM. Pico984GB/s calculado no clock de memória observado. E4M3+Arm em248³ chega a~1000GB/s porque44MiB cabem naL2 de72MiB; no maior domínio cai a570GB/s. No Fletcher em536³ FP64 usa14% do pico eFP32 77%. Clock gráfico2760→2535, memória constante: FP64 Fletcher1,089× mais lento, HotSpot1,005×. Na carga1024×1024×32, ganho/redução de bytes=0,86–1,03 noHotspot,3–5 noFletcher. Interpretação convergente do relatório, com teste de clock independente; contadores de tráfego real ainda não usados.')
fig(OLD/'effective_bandwidth_vs_peak.png',y=85,maxh=277,x=24,maxw=455)
h.flat_metric(498,103,194,'1,089×','Fletcher FP64\nao reduzir o clock',red,30)
h.flat_metric(498,233,194,'1,005×','HotSpot3D FP64\nno mesmo teste',blue,30)
micro('Clock: 2.760 → 2.535 MHz · Banda efetiva estimada por tráfego mínimo; cache explica valores próximos/acima do pico')

start(6,'Domínios maiores aumentam o peso das cópias','Vazão dos kernels, transferências e capacidade em função da malha',
      'Pré-relatório: Seção 4.3, Figuras 17–18',
      'HotSpot3D mantém~4e10 atualizações, reduzindo passos quandoN cresce (42em984³); Fletcher500passos, trabalho cresceN³. Hotspot pico nos domínios pequenos/L2 e estabilização perto600³; cópias mediana42%, máximo53% em984³. Fletcher vazão cresce1,76× de120³a536³, cópias mediana6,6% no maior. Cinza são todas as estratégias; realces FP64, FP32, E4M3+Arm. Capacidade do painel direito é calculada com memória livre e conferida nas alocações disponíveis; não são todos máximos executados. Todos os gráficos de desempenho/erro usam apenas domínios comuns completos, sem FP64 ausente.')
fig(OLD/'scaling_copies_capacity.png',y=84,maxh=273)
takeaway('Cópias chegam a 53% do tempo no HotSpot3D; no Fletcher permanecem pequenas',size=15)

start(7,'Menos bytes permitem problemas maiores','Limites calculados a partir da memória livre, conferidos com as alocações',
      'Pré-relatório: Figura 18 e análise de memória da Seção 4.3',
      '23688MiB livres. HotSpotFP64 até984³; E4M3+Arm calculado2008³,8,5×pontos. Fletcher FP64 até536³; E4M3+Arm calculado760³, modelo aindaFP32; modeloBF16 pode ir856³. Limites calculados, não máximos todos medidos: E4M3Hot medido1464³ e recusado2040³; E4M3Fletcher medido536³. As28estratégias com recusa foram recusadas acima do limite calculado. NVML pico=0,860GiB+1,0009×memória alocada,R²0,999998; termo fixo do contexto reduz ganho percentual em problemas pequenos. Dados acima da capacidade doFP64 servem apenas à capacidade, sem speedup/erro.')
fig(NEW/'capacidade.png',y=95,maxh=251)
takeaway('HotSpot3D em 8 bits: até 8,5× mais pontos na mesma GPU',size=18)
micro('O contexto CUDA acrescenta cerca de 0,86 GiB ao pico NVML; capacidade calculada não equivale a erro validado')

start(8,'O erro separa estratégias que parecem equivalentes','Distribuição entre domínios · referência FP64 · uma amostra por domínio',
      'Pré-relatório: Seção 4.4, Figura 19 e limites de aceitação',
      'Seleção de7estratégias por aplicação da Figura19, mesmos valores do caderno. Boxplots entre15domíniosHot e14Fletcher; todas as demais no relatório. Tracejado noFletcher:0,0110518 de L2 relativo em248³,10% da estimativa de discretização. Quatro de37 passam:dw32,fp32,q32,fp16s. Tolerância da aplicação NÃO é L2≤0,1: Fletcher usa erro máximo absoluto normalizado por max|referência|≤0,1;7/37 estratégias passam em todos14domínios. HotSpot tolera erro máximo≤0,001K:Ozaki,Q32+Inc,FP32+Inc,FP32+Inc+SR passam nos15domínios; FP32 uniforme13/15;nenhuma abaixo32bits. Richardson noHot cúbico é inconclusivo no nível do arredondamentoFP64. Não tratar o limite negativo como tolerância. FP64 é referência computacional.')
fig(NEW/'erro_dominios.png',y=88,maxh=253)
takeaway('Fletcher em 248³: apenas 4 de 37 estratégias ficam abaixo do limite de discretização',size=15)
micro('Limite de discretização (L2) e tolerância da aplicação (erro máximo) são critérios distintos')

start(9,'O erro estabiliza na difusão e cresce na onda','Evolução temporal e efeito do arredondamento estocástico',
      'Pré-relatório: Figura 20 e hipóteses H3–H4',
      'Seleção explícita da Figura20. HotSpot512×512×8/20000passos, Fletcher248³/500passos. Mediana errofinal/errometade:1,00Hot e2,34Fletcher. SR reduz erro em186/195 comparaçõesHot e0/168Fletcher nos domínios completos. NoHot, em16bits, incremento+SR reduz erro44× em mediana em relaçãoArm e em13/15domínios. Q8+Inc+SR erra menos queFP16+Arm em13/15. Na carga longaFP16+Inc+SR tem5,9e−6 contraFP32 1,8e−4; nos15domínios cúbicosFP32 fica abaixo. A conclusão depende da carga. Só15estratégiasHot têm evolução temporal neste conjunto; não extrapolar para todas. Difusão e onda são interpretação do relatório, não teste causal isolado da dissipação.')
fig(NEW/'evolucao.png',y=88,maxh=253)
takeaway('SR reduz o erro: 186/195 comparações no HotSpot3D; 0/168 no Fletcher',size=16)
micro('HotSpot3D: 512×512×8, 20.000 passos · Fletcher: 248³, 500 passos · seleção de curvas da figura completa')

start(10,'A perda de estrutura aparece no campo de ondas','Fletcher · t = 0,40 s · mesmo plano xz e mesmas escalas em todas as estratégias',
      'Pré-relatório: Figuras 21–22; quadros selecionados do solver',
      'Seleção de6estratégias dos quadros da Figura21/22 emt0,40s. FP64/FP32 frente elíptica e estruturas internas semelhantes; FP16Arm preserva frente mas tem ruído interior; BF16Arm maior ruído; E4M3Esc ruído domina; BF16uniforme diverge. Topo=p; baixo=|p−pFP64|. A diferença é localizada na região já percorrida pela onda e aumenta com a redução dosbits. Campo linear com faixa±1,4e−2neste instantâneo, diferença log1e−14a10. Os GIFs seguintes usam escala asinh global ao longo do tempo; não comparar sua cor numericamente com a escala linear deste instantâneo.')
names=['FP64','FP32','FP16 + Arm','BF16 + Arm','E4M3 + Esc','BF16']
for j,name in enumerate(names):t(100+j*99,99,98,26,name,11.5,ink,True,align='CENTER')
h.image_asset(NEW/'campo_e_diferenca.png',100,127,591)
t(27,154,70,44,'Campo\np',14,blue,True)
t(27,255,73,51,'Diferença\npara FP64',13,red,True)
h.image_asset(NEW/'escala_campo.png',122,331,245)
h.image_asset(NEW/'escala_diferenca.png',421,331,245)
micro('As diferenças se concentram onde a onda já passou; em BF16 uniforme, a simulação diverge')

start(11,'O erro espacial também é quantificável','Fletcher · 1.906.624 pontos amostrados · instante final',
      'Pré-relatório: Figura 23; erro_por_ponto_quantis.csv',
      'Mesma normalização e quantis daFigura23: erroabs/max|pFP64| no instantefinal. Seleção8estratégias; caixaP25–75,bigodesP1–99,×máximo;errozero no piso1e−12. FP32 mediana2,4e−7,P99 2,5e−5;FP16Arm mediana1,2e−4,P99 6,5e−3. No conjunto completo,14estratégias têm mediana≥0,1 da amplitude do campo. Esta medida por ponto não é a mesma métrica queL2 global. A amostra é regular do volume, não todos os pontos da malha. Os GIFs seguintes mostram o aspecto do erro nos formatos≤8bits.')
fig(NEW/'erro_por_ponto.png',y=89,maxh=253)
takeaway('Em 14 estratégias, metade dos pontos erra pelo menos 10% da amplitude do campo',size=15)
micro('Caixa: P25–P75 · bigodes: P1–P99 · ×: máximo · tracejado: 10% da amplitude da referência')

start(12,'A fronteira reúne as escolhas mais eficientes','248³ · tempo e erro lidos juntos · todas as estratégias nos pontos; fronteira em destaque',
      'Pré-relatório: Seção 4.5 e Figura 24',
      'Mesmo conjunto da Figura24, reexpressado em dispersão. Uma estratégia é não dominada quando nenhuma outra é mais rápida e mais precisa. HotSpot10nafronteira; Q32Incmesmosbytes e tempoFP32(diferença0,1%),erro286×menor. Fletcher4nafronteira:dw32,fp32,fp16s,fp16smbf16. FP16Arm10,62×,L2 0,00779abaixo0,01105. Maisrápida11,39×temerro2,3×acimadolimite, mas dentro tolerânciamax0,1. BF16 uniforme diverge apesar11,32×. ParesFP32:8,06scontra12,55s,1,56×,L2 9,2e−14;Ozaki1,125scontra1,059s,L2 2e−15,nãoganha. FP64nativoomitido eixoerrozero. Comparações de médias não são afirmações de significância.')
fig(NEW/'fronteira.png',y=85,maxh=266)
takeaway('Q32 + Inc: mesmo tempo e ~286× menos erro que FP32 no HotSpot3D',size=16)
micro('Fletcher: FP16 + Arm atinge 10,62× sobre FP64 e permanece abaixo do limite de discretização')

start(13,'As diferenças medidas superam a variabilidade','20 réplicas por célula em 248³ · atípicos preservados e análise de sensibilidade',
      'Pré-relatório: Figuras 12 e 25; Seção 4.6',
      'CV de kernels mediano0,02%Hotspot0,04%Fletcher,máximo0,2385%. Gráficoesquerdo:umaestratégia/ponto;direito:célulaE5M2Arm/512×512×8,20execuções,reveladoisgrupos. NoE1 6de600marcadasIQR,todasmantidas; três célulasbimodais,1,0–4,8%separação,causa nãoisolada. Sensibilidade de speedupentre média,mediana e médiasematípicosaté2,1%. E2 compara poucasréplicas,amplitudeno lugardoIC. Nãoalegarindependênciaentre máquinas:sessão,nó,binárioscompartilhados. NúcleosdeCPU/GPUeoutrosprocessoscontroladosnosregistros.')
fig(OLD/'repeatability_and_bimodal_cell.png',y=100,maxh=242)
takeaway('CV mediano: 0,02% no HotSpot3D e 0,04% no Fletcher',size=18)
micro('Manter ou retirar os 6 valores marcados por IQR muda os speedups em no máximo 2,1%')

start(14,'As dificuldades levaram a correções verificáveis','Corretude antes de desempenho; controles definidos a partir do comportamento observado',
      'Pré-relatório: Discussão, pp. 22–23; DEC-003, DEC-020 e DIFF-32',
      'OriginalHotspotdevolven−1;correçãonaversãoadaptadacom50verificaçõesregressão;originalintacto. FP64regimeapós160–230msmotivawarmupportempo. ParesFP32inicialmente~1e−6 devidoacontraçãoFMA;−fmad=false emdw32restaurou~1e−13,PTXsemFP64testado. Trava2535foiescolhidacomsobredetodasasestratégiasparanãointerferirlimitepotência. Relatórioregistra14suítesnotupi5aprovadasantesdacoleta; nãoforamrerodadasnestaediçãodoslides. TransparênciadeIA:ClaudeOpus5.5/ClaudeCodeconformeSeção3.5;execuçãonosnós apósplanejamentovalidadopeloautor;modeloviu código,desenhos,registros,figuras;Codex/OpenAI reorganizouestes19slidesnativoseadaptoufigurasapartirdoprérelatório;aceitaçãoporfontes,cálculos,verificaçõesderenderedados,comrevisãocientíficadoautor.')
for j,(big,head,body,c) in enumerate([('n−1 → n','Estado final correto','HotSpot3D: buffer corrigido\ne coberto por regressão',blue),
  ('160–230 ms','Regime do FP64','Aquecimento por tempo\nantes da região medida',orange),
  ('10⁻⁶ → 10⁻¹³','Emulação consistente','Contração de FMA desativada\nna variante de pares FP32',red)]):
    x=27+j*226;t(x,118,211,62,big,30,c,True);rule(x,191,x+207,191,c,1.5);t(x,210,213,30,head,17,c,True);t(x,250,213,68,body,15)
takeaway('14 suítes executadas no nó: física, precisões, igualdade CPU/GPU e acessos à memória',size=15)
micro('Apoio de IA documentado: Claude Opus 5.5 no desenvolvimento/análise; Codex nesta apresentação')

start(15,'A escolha da precisão depende da aplicação','Síntese dos resultados medidos e dos limites de aceitação',
      'Pré-relatório: Discussão e Conclusões',
      'Hotspotlimitadopormemória,Q32IncmesmotempoFP32mas286×menosL2;eFP32Inc,FP32IncSR,Q32Inc,Ozakiatendem0,001Knos15domínioscúbicos.Nenhumaabaixo32passa tolerância. FletcherFP64limitadoporcálculo,FP16Arm10,62×FP64e~1,14×FP32,comL2de0,00779<0,01105;formatos≤8bitsnãopassammaxnormalizado0,1emtodos14domínios,apesardoreduzirmemória. AchadosválidosparaRTX4090cargasmedidas,semgeneralizararquiteturas. PróximospassosdoPDF:reforçarreplicações,maiscurvasHotSpot,investigar bimodalidade,testarhipótesesdiretamentenoutrasGPUs. O foco deste encerramentoéainterpretaçãodoquef oimedido,semexibircampanhasplanejadascomoseramresultados.')
t(27,105,311,32,'HotSpot3D',24,blue,True);t(377,105,310,32,'Fletcher',24,red,True)
t(27,153,311,36,'Q32 + Inc',24,blue,True);t(377,153,310,36,'FP16 + Arm',24,red,True)
t(27,207,311,60,'~286×',42,blue,True);t(377,207,310,60,'10,62×',42,red,True)
t(27,271,311,71,'menos erro que FP32\nno mesmo tempo e com os mesmos bytes',18)
t(377,271,311,71,'sobre FP64, dentro do limite\nL2 = 0,0078 < 0,011',18)
micro('Resultados da RTX 4090 nas cargas medidas · menor formato nem sempre produz a melhor combinação de tempo e erro')

# Comparações suplementares são parte da narrativa dos resultados, não um apêndice final.
groups=json.loads((ROOT/'results/etapa2_slides/gifs/groups.json').read_text())
vm=json.loads((ROOT/'results/propagation_tupi5_20261108T194246Z/videos_manifest.json').read_text())
value_stops=[(0,(8,48,107)),(.25,(10,111,156)),(.46,(214,232,240)),(.5,(250,250,250)),(.54,(245,220,212)),(.75,(196,60,40)),(1,(102,0,0))]
diff_stops=[(0,(0,0,4)),(.25,(60,15,110)),(.5,(140,41,129)),(.7,(222,73,104)),(.85,(254,159,109)),(1,(252,253,191))]
def colour(stops,u):
    for (a,ca),(b,cb) in zip(stops,stops[1:]):
        if a<=u<=b:return '#'+''.join(f'{round(ca[k]+(u-a)/(b-a)*(cb[k]-ca[k])):02x}' for k in range(3))
    return '#'+''.join(f'{v:02x}' for v in stops[-1][1])
titles=['64 e 32 bits preservam a frente da onda','FP16 preserva a onda; BF16 uniforme diverge','Em 8 bits, o ruído domina o interior da onda','Abaixo de 8 bits, estruturas internas se perdem']
for k,(stem,g) in enumerate(groups['groups'].items(),16):
    start(k,titles[k-16],'',f'Vídeo e GIF: {stem}',
          f"Comparação sincronizada do campo real p (superior) e |p−pFP64| (inferior), plano xz,248³,0,5s. Estratégias: {', '.join(g['ids'])}. GIF50quadros,888×464,mesmoscheckpointsdosMP4,semnormalizaçãoporquadro.Campocomescalaasinhglobal,vmax={vm['value_scale']['vmax']},linear={vm['value_scale']['linear']};diferençalog1e−14a1e1;magenta=nãofinito.Animaçãoétempofísico,nãovelocidadedeexecução.EsseGIFéintercaladonosresultadosespaciais,forados15slidesprincipais.")
    gx,gy,gw=143,100,550;step=gw*(groups['panel']+groups['gap'])/groups['width'];cw=gw*groups['panel']/groups['width']
    for j,name in enumerate(g['names']):
        name=name.replace(' (referência)','').replace('FP64 + Emu (2×FP32)','Emu 2×FP32')
        t(gx+j*step-4,75,cw+8,25,name,11,ink,True,align='CENTER')
    h.image_asset(ROOT/f'results/etapa2_slides/gifs/{stem}.gif',gx,gy,gw)
    for yy,label,stops in [(106,'Campo p',value_stops),(248,'|p − p₆₄|',diff_stops)]:
        t(27,yy,108,25,label,15,blue if yy==106 else red,True);top=yy+31
        for j in range(32):mark(29,top+j*2.2,12,2.3,colour(stops,1-j/31))
        for dy,lab in ([(0,'+0,347'),(35,'0'),(70,'−0,347')] if yy==106 else [(0,'10¹'),(38,'10⁻⁷'),(70,'10⁻¹⁴')]):
            t(44,top+dy-5,82,18,lab,10,gray)
        t(27,yy+112,111,20,'Escala asinh' if yy==106 else 'Escala log',10,gray)
    micro('Fletcher · plano xz · 248³ · 0,5 s simulados · mesmas escalas em todas as animações')

order=[*range(1,11),16,17,11,18,19,12,13,14,15]
speaker_notes={
1:'A pergunta do trabalho é quanto se ganha em tempo e memória ao reduzir a precisão, e quanto isso custa em fidelidade numérica. Os resultados apresentados vêm de medições na RTX 4090. A capa mostra campos reais do Fletcher no mesmo instante e na mesma escala de cores.',
2:'Todos os dados desta apresentação são do tupi5 do PCAD, com GPU exclusiva e contêiner Nix. Foram selecionadas 6.254 execuções: 600 em cargas de referência, 4.054 na varredura e 1.600 no estudo de repetibilidade. O design em R explicita aplicação, estratégia e carga e registra sementes e ordem aleatorizada. E1 usa permutação única; E2 e E3, blocos por réplica. São 20 réplicas por célula em E1/E3; os maiores domínios de E2 têm duas réplicas completas. E1 usa 2.760 MHz e aquecimento de 1.000 ms; E2/E3 usam 2.535 MHz e 200 ms. Os tempos de travas distintas só se encontram no teste de gargalo identificado. O total cobre alocação a liberação; eventos CUDA medem kernels e cópias; NVML amostra em thread a cada 20 ms. Todas as execuções selecionadas estavam na trava e sem interferência detectada. O runner Python preserva registros, tentativas, hashes e inventário; o caderno Jupyter/R intercala código, gráficos e interpretação e gera os números do relatório. As seis verificações de integridade passaram. Código do design, scripts e caderno acompanham o pacote.',
3:'A matriz mostra as 80 combinações implementadas: 42 no HotSpot3D e 38 no Fletcher. O nome de uma estratégia combina formato e atualização. Arm reduz o armazenamento e calcula/acumula em FP32; Inc calcula o incremento em FP32 antes de atualizar o estado; SR usa arredondamento estocástico reproduzível por célula e passo. Esc usa escala fixa. FP8 e FP4 são formatos de armazenamento, sem aritmética escalar nativa nesses formatos nem uso de Tensor Cores. Formatos de 4 a 7 bits ocupam um byte. Entradas, modelo e conversões estão registrados separadamente.',
4:'Os tempos absolutos antecedem a comparação por razões. Em 248³, com 20 execuções por célula, o HotSpot3D cai de 1,059 s em FP64 para 0,555 s em FP32 e 0,125 s com E4M3 + Arm. O Fletcher cai de 12,55 s em FP64 para 1,34 s em FP32 e 1,18 s com FP16 + Arm. No HotSpot3D, 36 das 41 estratégias reduzidas superam o FP32; no Fletcher, 10 das 37. Esta figura seleciona oito estratégias por aplicação para projeção; a figura completa do pré-relatório contém todas. Rapidez deve ser avaliada junto ao erro, mostrado adiante.',
5:'A banda efetiva usa o mínimo de bytes por atualização e o tempo dos kernels; não é uma leitura de tráfego DRAM por contador. O pico no clock de memória observado é de 984 GB/s. O estado de 8 bits do HotSpot3D em 248³ ocupa 44 MiB e cabe na L2 de 72 MiB, explicando estimativas próximas ou acima do pico de DRAM. No maior domínio, E4M3 + Arm cai para cerca de 570 GB/s. O FP64 do Fletcher usa apenas 14% do pico no maior domínio; FP32, 77%. Ao reduzir o clock gráfico de 2.760 para 2.535 MHz, com memória constante, o tempo de FP64 do Fletcher cresce 1,089×, a razão das travas; o do HotSpot3D, 1,005×. Essas evidências sustentam os gargalos descritos no relatório.',
6:'No HotSpot3D, o número de passos diminui com N para manter aproximadamente 4×10¹⁰ atualizações; são 42 passos em 984³. No Fletcher, são sempre 500 passos e o trabalho cresce com N³. As curvas em cinza são todas as estratégias e os realces são FP64, FP32 e E4M3 + Arm. No HotSpot3D, o pico de vazão está nos domínios pequenos, com estabilização perto de 600³, e as cópias chegam a 42% do total em mediana e 53% no máximo. No Fletcher, a vazão cresce 1,76× entre o menor e o maior domínio e as cópias permanecem pequenas. A comparação de cópias também depende do tipo de memória do host, fixada no HotSpot3D e paginável no Fletcher. Os limites de capacidade no painel são calculados, conforme a próxima figura.',
7:'Os limites são calculados a partir dos bytes por ponto e dos 23.688 MiB livres e conferidos com as alocações disponíveis. Não são todos máximos efetivamente executados. No HotSpot3D, FP64 permite 984³ e E4M3 + Arm permite, pelo cálculo, 2.008³: 8,5× mais pontos. O E4M3 + Arm foi executado até 1.464³ e houve recusa em 2.040³. No Fletcher, FP64 vai até 536³ e E4M3 + Arm tem limite calculado de 760³, pois o modelo permanece FP32. As 28 estratégias que tiveram alguma recusa foram recusadas acima do limite calculado. O pico NVML contém cerca de 0,86 GiB de contexto CUDA, além da memória da aplicação. Acima da capacidade do FP64 não se calculam erro ou speedup sobre uma referência ausente.',
8:'A figura seleciona sete estratégias por aplicação dos boxplots completos do pré-relatório: um ponto por domínio, 15 domínios no HotSpot3D e 14 no Fletcher. No Fletcher em 248³, quatro das 37 estratégias reduzidas passam no limite de discretização de L2 relativo, aproximadamente 0,011: pares de FP32, FP32, Q32 e FP16 + Arm. O limite de discretização é distinto da tolerância da aplicação. A tolerância do Fletcher usa erro máximo absoluto dividido pela amplitude máxima da referência, até 0,1; sete estratégias passam em todos os 14 domínios. No HotSpot3D, a tolerância é erro máximo até 0,001 K: Ozaki, Q32 + Inc, FP32 + Inc e FP32 + Inc + SR passam nos 15 domínios; FP32 uniforme passa em 13. Nenhuma abaixo de 32 bits passa. Richardson no HotSpot3D cúbico fica inconclusivo no nível do arredondamento do FP64. FP64 é referência computacional.',
9:'São curvas selecionadas da figura completa. A carga do HotSpot3D tem 512×512×8 pontos e 20.000 passos; o Fletcher usa 248³ e 500 passos. Da metade ao fim, o erro muda 1,00× no HotSpot3D e 2,34× no Fletcher, em mediana. SR reduz o erro em 186 de 195 comparações no HotSpot3D e em nenhuma das 168 no Fletcher. Na carga longa, FP16 + Inc + SR fica abaixo de FP32 uniforme; isso não se repete nos 15 domínios cúbicos, em que FP32 é mais preciso. A vantagem depende da carga. No mesmo formato de 16 bits, a forma de incremento com SR reduz o erro em 44× em mediana diante de Arm nos domínios cúbicos. O conjunto temporal do HotSpot3D cobre 15 estratégias. A leitura sobre amortecimento e transporte é a interpretação do relatório, sem um teste causal isolado de dissipação.',
10:'Estes são seis quadros selecionados das Figuras 21 e 22, em t = 0,40 s. O campo está acima e a diferença absoluta para FP64 está abaixo. FP32 preserva a frente elíptica e estruturas próximas à fonte; FP16 + Arm preserva a frente, mas adiciona ruído na região percorrida; BF16 + Arm tem ruído maior. E4M3 + Esc perde estruturas internas. BF16 uniforme diverge. O erro fica na região que a onda alcançou. A escala de campo deste instantâneo é linear, aproximadamente ±0,014; a diferença tem escala logarítmica de 10⁻¹⁴ a 10¹. Os GIFs seguintes usam escala asinh global ao longo do tempo, declarada na legenda, por isso suas cores não devem ser comparadas numericamente com as deste instantâneo.',
11:'A medida usa 1.906.624 pontos amostrados regularmente no volume, no instante final. O erro absoluto de cada ponto é dividido pelo máximo absoluto da referência. Caixa: P25 a P75; bigodes: P1 a P99; ×: máximo. Valores nulos são mostrados no piso de 10⁻¹². No conjunto completo, 14 estratégias têm mediana de erro de ao menos 10% da amplitude. O FP32 tem mediana de 2,4×10⁻⁷ e P99 de 2,5×10⁻⁵; FP16 + Arm, mediana de 1,2×10⁻⁴ e P99 de 6,5×10⁻³. Esta distribuição por ponto complementa o L2 global. A figura seleciona oito estratégias da figura completa do relatório. Os GIFs seguintes tornam visível o comportamento dos formatos de 8 bits ou menos.',
12:'A dispersão usa os mesmos pontos da Figura 24 e destaca a fronteira: nenhuma alternativa é ao mesmo tempo mais rápida e mais precisa. No HotSpot3D, Q32 + Inc usa os mesmos bytes e leva praticamente o tempo do FP32 (diferença de 0,1%), com erro 286× menor. No Fletcher, a fronteira contém pares de FP32, FP32, FP16 + Arm e FP16 + Arm + Meio BF16. FP16 + Arm atinge 10,62× com L2 de 0,00779, abaixo do limite de 0,01105. A alternativa mais rápida chega a 11,39×, mas excede esse limite estrito em 2,3×, embora atenda à tolerância de erro máximo da aplicação. BF16 uniforme é rápido e diverge, mostrando por que velocidade sozinha não basta. A emulação por pares de FP32 acelera 1,56× sobre FP64 com erro de 9,2×10⁻¹⁴; Ozaki não acelera o HotSpot3D. FP64 nativo é omitido do eixo log por ter erro zero. As comparações são das médias medidas, sem afirmar significância.',
13:'O gráfico da esquerda mostra um CV de kernels por estratégia em 248³, com 20 réplicas; o da direita mostra as 20 execuções de uma célula das cargas de referência. O CV mediano é 0,02% no HotSpot3D e 0,04% no Fletcher; o máximo é 0,2385%. O IQR marcou seis das 600 execuções de referência, e todas foram mantidas. Três células apresentam dois grupos, separados por 1,0% a 4,8%; a causa permanece não isolada. O speedup muda no máximo 2,1% ao comparar média, mediana e média sem valores marcados. No experimento de escala usam-se amplitudes com poucas réplicas. As réplicas compartilham nó, sessão e binários e estimam variação entre execuções, não entre máquinas.',
14:'O pré-relatório descreve três exemplos de mudanças guiadas por dificuldades observadas. O HotSpot3D original devolvia o estado anterior; a versão adaptada corrige o buffer e tem teste de regressão com 50 verificações, preservando o original. O FP64 precisou de 160 a 230 ms para atingir regime, motivando aquecimento por tempo antes da medição. A contração de FMA pelo compilador destruía o termo exato de produto nos pares de FP32; desativá-la nessa variante reduziu o erro da ordem de 10⁻⁶ para 10⁻¹³. O relatório registra 14 suítes aprovadas no próprio nó antes da coleta; elas não foram executadas novamente durante a edição dos slides. O uso de Claude Opus 5.5/Claude Code no desenvolvimento, coleta, gráficos e texto está documentado na Seção 3.5 do relatório, com decisões e validações do autor. Codex/OpenAI organizou esta apresentação a partir dos PDFs, código, tabelas e imagens locais, com autonomia de edição autorizada. Foram conferidos fontes, cálculos, registros, quantidade e ordem dos slides, renders e integridade das animações. A interpretação científica cabe ao autor.',
15:'O resultado principal é uma escolha de estratégia condicionada à aplicação e ao critério de erro. No HotSpot3D, a redução de bytes explica o ganho, mas Q32 + Inc entrega praticamente o tempo e a memória de FP32 com erro muito menor e atende à tolerância nos domínios medidos. No Fletcher, quase todo o ganho vem de sair do FP64 limitado pelo cálculo: FP16 + Arm é uma escolha que preserva o limite de discretização em 248³, ao contrário de formatos muito pequenos. Os resultados são da RTX 4090 e das cargas medidas, sem generalizar arquiteturas. O pré-relatório indica como continuidade ampliar réplicas e curvas, investigar a bimodalidade e avaliar outras GPUs; o encerramento destaca as conclusões sustentadas pelo conjunto já obtido.'}
for s in h.S:
    n=int(s['id'][-2:])
    if n<=15:
        s['notes']=speaker_notes[n]+f"\n\nFonte principal: report/etapa2/pre_relatorio.pdf. Referência: {s['sources'][-1]}."
    else:
        g=list(groups['groups'].values())[n-16]
        s['notes']=(f"Comparação animada sincronizada das estratégias {', '.join(g['ids'])}. O campo p está na linha superior e |p − p(FP64)| na inferior, no plano xz que passa pela fonte. "
          f"Fletcher, 248³, 0,5 s simulados. Cada GIF tem 50 quadros, 888×464 pixels, gerados dos mesmos checkpoints medidos usados nos vídeos MP4. "
          f"Todas as animações usam escalas globais fixas: campo asinh, vmax={vm['value_scale']['vmax']}, linear={vm['value_scale']['linear']}; diferença logarítmica de 10⁻¹⁴ a 10¹. "
          "Magenta indica valor não finito. O tempo é físico, não duração da execução. Estas comparações são intercaladas na discussão espacial do erro e não entram nos 15 slides principais. "
          "Fonte: pré-relatório, Figuras 21–23; analysis/render_comparison_gifs.py e videos_manifest.json.")
manifest={'presentation_id':'18fDiOyHdvxQ4H1vKcsNHaiL7436V38QQe5H62M3s-Zg','source_pdf':str(PDF.relative_to(ROOT)),
          'source_pdf_sha256':hashlib.sha256(PDF.read_bytes()).hexdigest(),'main_slides':15,'supplementary_slides':4,
          'order':[f'e2_20261109_{n:02d}' for n in order],'slides':[]}
for s in h.S:
    requests=[r for r in s['requests'] if 'createSlide' not in r]
    for j in range(0,len(requests),180):(OUT/f"{s['id']}_part{j//180:02d}.json").write_text(json.dumps(requests[j:j+180],ensure_ascii=False))
    (OUT/f"{s['id']}_images.json").write_text(json.dumps(s['images'],ensure_ascii=False))
    manifest['slides'].append({k:v for k,v in s.items() if k not in ('requests','images','counter')})
(OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
print(json.dumps({'slides':len(h.S),'main':15,'supplementary':4,'images':sum(len(s['images']) for s in h.S),'out':str(OUT)},ensure_ascii=False))
