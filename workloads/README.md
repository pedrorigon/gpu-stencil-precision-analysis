# Stencil workloads

`stencil.sh` is the ReproHPC execution template. Stage `stencil_dispatch.py` alongside it. ReproHPC delivers the pinned source, image and plan CSV. The template builds stencil, selects the dispatched row and calls the native instrumented application. For clock verification it runs the selected stencil load for the duration requested by ReproHPC.

`fletcher/` and `hotspot3d/` hold catalogs of workloads. `strategy-catalog.json` records scientific strategies and kernel implementations, with aliases linked to `strategies.json`. `stencil/` contains the native instrumentation and numerical procedures. Supply factor levels and application-compatible cases when invoking ReproHPC. [Working commands and evidence](../docs/reprohpc-integration.md)
