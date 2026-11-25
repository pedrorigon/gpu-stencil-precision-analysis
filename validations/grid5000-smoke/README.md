# grid5000-smoke

Draft operational check of a Grid'5000 deployment on one `chuc` node (Lille, A100 SXM4 40 GB): Kadeploy, provisioning, host controls through the provisioned helper, the stencil build and the publication of four rows. It repeats the treatments, seed and order of [publication-smoke](../publication-smoke/experiment.json), so both smokes share one plan. Nothing here has run: D12 keeps field tests on PCAD until Grid'5000 validation is authorized ([DEC-062](../../docs/06-decisoes-e-pendencias.md)).

## Before the first run

- Clone the project in the Lille home at a revision that contains `runtime.bundle_base`, and copy the x86_64 image archive to the path in `runtime.image_archive`.
- Read the `debian13-big` version with `kaenv3 -p debian13-big -u deploy` and pin it as `KAENV_VERSION`.
- Plan the window with the Lille rules in the [Grid'5000 guide](../../docs/grid5000-operational-and-experimental-guide.md). Deployment and provisioning count against the walltime.

## Procedure

ReproHPC runs from the submodule with the system Python, on the frontend and again on the node. Export `REPROHPC_REVISION` the same way on both sides: the receipt binds the compiled definition, which includes it.

```bash
reprohpc() { PYTHONPATH="$HOME/gpu-stencil-precision-analysis/external/reprohpc" python3 -m reprohpc "$@"; }
cd ~/gpu-stencil-precision-analysis
git submodule status external/reprohpc | grep -q '^ ' && test -z "$(git -C external/reprohpc status --porcelain)" &&
  export REPROHPC_REVISION="$(git -C external/reprohpc rev-parse HEAD)"

# Lille frontend: an interactive deploy job; its shell stays on the frontend
oarsub --project ufrgs -q default -t deploy -l host=1,walltime=2:00:00 -p "cluster = 'chuc'" -I

# In that shell: preview the Kadeploy command and provisioning hashes, then apply
deploy=(experiment deploy validations/grid5000-smoke --target chuc --deployment sites/deployment/grid5000.json --image debian13-big
        --image-revision "$KAENV_VERSION" --provision sites/grid5000/provision-debian13.sh)
reprohpc "${deploy[@]}"
reprohpc "${deploy[@]}" --apply --receipt ~/grid5000-smoke.receipt.json

# On the deployed node, as the ordinary user: connect, repeat the first three commands, then run
ssh "$(head -n 1 "$OAR_FILE_NODES")"
reprohpc experiment run validations/grid5000-smoke --target chuc --deployment sites/deployment/grid5000.json \
  --mode allocation --allow-draft \
  --allocation-receipt ~/grid5000-smoke.receipt.json --state ~/.reprohpc/grid5000-smoke
```

## What the provisioning installs

[provision-debian13.sh](../../sites/grid5000/provision-debian13.sh) adapts a colleague's Kadeploy postinstall to this runtime: Podman with the NVIDIA Container Toolkit and a CDI specification, rootless container storage on the node's local disk, subordinate IDs for the deploying user, plus `git`, `numactl` and `linux-cpupower`. ReproHPC first installs its control helper behind a sudo rule limited to it; the script grants no general sudo right. Its output records the fingerprint of the NVIDIA repository key, which the first verified run should pin.

GPU clock and power writes stay outside the `grid5000` policy until the site confirms them for `chuc`. The build must select `sm_80` for the A100; check it in the build record of the first run.
