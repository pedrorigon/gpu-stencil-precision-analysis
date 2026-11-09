#!/usr/bin/env Rscript
# Adapta as figuras 18, 19, 20 e 23 do pré-relatório para projeção.
# Lê os mesmos dados do caderno; não executa ou inventa experimentos.
invisible(Sys.setlocale("LC_CTYPE", "C.UTF-8"))
suppressPackageStartupMessages({library(dplyr); library(tidyr); library(readr); library(ggplot2); library(patchwork); library(ggrepel)})
source("analysis/theme_article.R")
out <- "results/etapa2_slides/apresentacao"
dir.create(out,recursive=TRUE,showWarnings=FALSE)
tab <- function(s) read_csv(paste0("results/etapa2/tables/",s,".csv"),show_col_types=FALSE)
red <- "#800000"; blue <- "#0A6F9C"; orange <- "#C46C00"; purple <- "#5E3C99"
col <- setNames(c(red,blue,orange,purple),STRATEGY_GROUPS)
app <- function(a) factor(if_else(a=="hotspot3d","HotSpot3D","Fletcher"),levels=c("HotSpot3D","Fletcher"))
num <- function(x,d=1) formatC(x,format="f",digits=d,decimal.mark=",")
loglab <- function(x) parse(text=sprintf("10^%d",round(log10(x))))
th <- function(sz=12) theme_minimal(base_size=sz,base_family="Liberation Sans")+
 theme(text=element_text(colour="#212121"),axis.text=element_text(colour="#444444"),panel.grid.minor=element_blank(),
 panel.grid.major=element_line(colour="#E8E8E8",linewidth=.3),strip.text=element_text(face="bold",size=rel(1.1)),
 legend.position="top",legend.title=element_blank(),plot.margin=margin(5,8,5,5),panel.spacing=unit(15,"pt"))
save <- function(p,n,w=9.3,h=3.5) ggsave(file.path(out,paste0(n,".png")),p,width=w,height=h,dpi=220,bg="white",device="png",type="cairo")

# Capacidade: mesma definição da Figura 18 (calculada, conferida com alocações).
cp <- tab("capacity_by_strategy") %>% filter(precision %in% c("fp64","fp32","fp16s","fp8e4m3s")) %>%
 mutate(app=app(application),name=factor(strategy_name(precision),levels=rev(c("FP64","FP32","FP16 + Arm","E4M3 + Arm"))),group=strategy_group(precision))
p <- ggplot(cp,aes(n_series,name)) + geom_segment(aes(x=0,xend=n_series,yend=name,colour=group),linewidth=5,lineend="butt")+
 geom_point(aes(colour=group),size=4)+geom_text(aes(label=paste0(n_series,"³")),hjust=-.3,size=4.2,family="Liberation Sans",fontface="bold")+
 facet_wrap(~app,ncol=2,scales="free_x")+scale_colour_manual(values=col,guide="none")+
 scale_x_continuous(expand=expansion(mult=c(.01,.30)))+labs(x="Maior N calculado para a malha N³",y=NULL)+th(13)+theme(panel.grid.major.y=element_blank())
save(p,"capacidade",h=3.2)

# Evolução: Figura 20 com seleção explícita para preservar legibilidade.
ev <- tab("error_over_time") %>% filter(l2>0) %>% mutate(app=app(application),name=strategy_name(precision))
sel <- list(hotspot3d=c("fp32","fp16s","fp16d","fp16dsr"),fletcher=c("fp32","fp16s","fp8e4m3s"))
d <- ev %>% filter((application=="hotspot3d" & precision %in% sel$hotspot3d)|(application=="fletcher" & precision %in% sel$fletcher))
ends <- d %>% group_by(application,precision) %>% slice_max(frac,n=1) %>% ungroup()
pc <- c(fp32=blue,fp16s=orange,fp16d=red,fp16dsr=purple,fp8e4m3s=purple)
p <- ggplot(d,aes(frac,l2,colour=precision,group=precision))+geom_line(linewidth=.8)+
 geom_text_repel(data=ends,aes(label=name),direction="y",nudge_x=6,hjust=0,size=3.8,family="Liberation Sans",min.segment.length=0,
 box.padding=.17,segment.size=.25,max.overlaps=Inf,seed=7,show.legend=FALSE)+
 facet_wrap(~app,ncol=2)+scale_colour_manual(values=pc,guide="none")+
 scale_y_log10(labels=loglab,breaks=10^seq(-14,2,4))+scale_x_continuous(breaks=c(0,50,100),limits=c(0,150),expand=expansion(mult=c(.01,.01)))+
 labs(x="Progresso da simulação (%)",y="Erro L2 relativo ao FP64 (escala log)")+th(12)+theme(panel.grid.major.x=element_blank())
save(p,"evolucao",h=3.35)

# Erro por ponto: normalização e quantis exatamente como na Figura 23.
q <- read_csv("data/tupi5/erro_por_ponto_quantis.csv",show_col_types=FALSE) %>% filter(step==max(step)) %>%
 filter(precision %in% c("fp32","fp16s","fp16ssr","bf16s","fp8e4m3s","fp8e4m3z","q8","bf16")) %>%
 mutate(across(c(p01,p25,p50,p75,p99,max),~pmax(.x/reference_max_abs,1e-12)),group=strategy_group(precision),name=strategy_name(precision)) %>%
 arrange(p50) %>% mutate(name=factor(name,levels=rev(name)))
p <- ggplot(q,aes(y=name))+
 geom_vline(xintercept=.1,linetype="dashed",colour=red,linewidth=.6)+
 geom_boxplot(aes(xmin=p01,xlower=p25,xmiddle=p50,xupper=p75,xmax=p99,fill=group),stat="identity",orientation="y",width=.55,colour="#444444",linewidth=.35,alpha=.8)+
 geom_point(aes(x=max),shape=4,size=2)+scale_x_log10(labels=loglab,breaks=10^seq(-12,6,3))+scale_fill_manual(values=col,guide="none")+
 labs(x="|p − p(FP64)| / máx |p(FP64)| · escala log",y=NULL)+th(13)+theme(panel.grid.major.y=element_blank())
save(p,"erro_por_ponto",h=3.35)

# Distribuição por domínio: Figura 19, com uma seleção legível, sem substituir o conjunto completo.
r <- read_csv("data/tupi5/execucoes.csv",show_col_types=FALSE,guess_max=20000) %>%
 filter(experiment=="scaling",common_grid,!is.na(acc_relative_l2_error),acc_relative_l2_error>0,precision!="fp64") %>%
 group_by(application,precision,grid_n) %>% summarise(l2=first(acc_relative_l2_error),.groups="drop")
sel <- list(hotspot3d=c("oz64","q32d","fp32","fp16s","fp16dsr","q8dsr","fp8e4m3s"),fletcher=c("dw32","fp32","q32","fp16s","bf16s","fp8e4m3s","bf16"))
draw <- function(a) {
 d <- r %>% filter(application==a,precision %in% sel[[a]]) %>% mutate(name=strategy_name(precision),group=strategy_group(precision))
 ord <- d %>% group_by(name) %>% summarise(m=median(l2),.groups="drop") %>% arrange(m) %>% pull(name)
 d <- d %>% mutate(name=factor(name,levels=rev(ord)))
 p <- ggplot(d,aes(l2,name))+geom_boxplot(aes(fill=group),outlier.shape=NA,width=.6,alpha=.45,linewidth=.3)+
 geom_point(aes(colour=group),size=1.1,alpha=.7,position=position_jitter(height=.08,width=0,seed=2))+
 scale_x_log10(labels=loglab,breaks=10^seq(-15,5,5))+scale_fill_manual(values=col,guide="none")+scale_colour_manual(values=col,guide="none")+
 labs(x="Erro L2 relativo ao FP64 (log)",y=NULL,title=if(a=="hotspot3d")"HotSpot3D · 15 domínios" else "Fletcher · 14 domínios")+
 th(11.5)+theme(plot.title=element_text(face="bold",size=13),panel.grid.major.y=element_blank(),axis.text.y=element_text(colour="#212121"))
 if(a=="fletcher")p<-p+geom_vline(xintercept=.01105183931685904,linetype="dashed",colour=red,linewidth=.5)
 p
}
save(draw("hotspot3d")|draw("fletcher"),"erro_dominios",h=3.35)

# Fronteira da Figura 24, com os mesmos pontos e menos rótulos na projeção.
tr <- tab("tradeoff_all_strategies_248") %>% filter(l2>0) %>% mutate(app=app(application),group=strategy_group(precision))
fr <- tr %>% filter(front) %>% arrange(app,l2)
lab <- tr %>% filter((application=="hotspot3d" & precision %in% c("q32d","fp32","fp8e4m3s"))|
 (application=="fletcher" & precision %in% c("dw32","fp32","fp16s","fp16smbf16"))) %>%
 mutate(label=case_when(precision=="dw32"~"Emu 2×FP32",precision=="fp16smbf16"~"FP16 + Arm + Meio BF16",TRUE~strategy_name(precision)))
p <- ggplot(tr,aes(l2,ratio))+geom_point(colour="#BDBDBD",size=2,alpha=.8)+
 geom_step(data=fr,linetype="dotted",colour="#555555",linewidth=.5)+
 geom_point(data=fr,aes(colour=group),size=3.2)+
 geom_text_repel(data=lab,aes(label=label),size=3.7,family="Liberation Sans",max.overlaps=Inf,seed=9,
 box.padding=.25,min.segment.length=0,segment.size=.2)+
 geom_vline(data=data.frame(app=factor("Fletcher",levels=c("HotSpot3D","Fletcher")),v=.01105183931685904),aes(xintercept=v),linetype="dashed",colour=red,linewidth=.5)+
 facet_wrap(~app,ncol=2)+scale_colour_manual(values=col,guide="none")+
 scale_x_log10(limits=c(1e-15,1e6),breaks=10^seq(-15,5,5),labels=loglab,expand=expansion(mult=.06))+
 scale_y_continuous(limits=c(0,12.7),breaks=c(0,4,8,12))+
 labs(x="Erro L2 relativo ao FP64 (log)",y="Speedup no tempo total sobre FP64 (×)")+th(12)
save(p,"fronteira",h=3.45)
cat("Figuras reproduzíveis em",out,"\n")
