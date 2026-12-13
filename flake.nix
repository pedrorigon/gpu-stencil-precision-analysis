{
  description = "gpu-stencil-precision-analysis: ambiente de software fixado (CUDA, CMake, Python, R, Quarto, fontes)";

  # Versões exatas em flake.lock: atualizar só com `nix flake update`, registrando a mudança em docs/06 (DEC-018).
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";
  # ReproHPC is the reprohpc submodule (DEC-058): its gitlink pins the framework commit.
  inputs.self.submodules = true;
  inputs.reprohpc = {
    url = "path:./reprohpc";
    inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs = { self, nixpkgs, reprohpc }:
    let
      lib = nixpkgs.lib;
      systems = [ "x86_64-linux" "aarch64-linux" ];  # tupi/poti (x86_64) e grace (aarch64) no PCAD
      # Mac de desenvolvimento (DEC-043): análise e testes de scripts, sem CUDA e sem medições.
      darwinSystems = [ "aarch64-darwin" ];
      # Pacotes NVIDIA do toolkit e o profiler da imagem de diagnóstico.
      isCuda = pkg: lib.any (p: lib.hasPrefix p (lib.getName pkg)) [ "cuda" "libnv" "nsight_compute" ];
      pkgsFor = system: import nixpkgs {
        inherit system;
        config.allowUnfreePredicate = isCuda;
      };
      forAllSystems = f: lib.genAttrs systems (system: f (pkgsFor system));
      forDarwinSystems = f: lib.genAttrs darwinSystems (system: f (pkgsFor system));

      # Pacotes de R da análise e fontes dos gráficos (analysis/theme.R): os mesmos no Linux e no Mac.
      analysisRPackages = pkgs: with pkgs.rPackages; [
        dplyr tidyr readr purrr stringr ggplot2 scales jsonlite knitr rmarkdown digest base64enc htmltools
      ];
      mkREnv = pkgs: pkgs.rWrapper.override { packages = analysisRPackages pkgs; };
      # Quarto 1.9.37 uses Pandoc 3.8.3; the locked nixpkgs contains Pandoc 3.7.
      mkQuarto = pkgs:
        let
          version = "3.8.3";
          assets = {
            x86_64-linux = { file = "linux-amd64.tar.gz"; hash = "c224fab89f827d3623380ecb7c1078c163c769c849a14ac27e8d3bfbb914c9b4"; };
            aarch64-linux = { file = "linux-arm64.tar.gz"; hash = "166a5a37387eb10bd4c4f242a8109beef755ac1e8d4eb039c6b5ebd1d918d8d7"; };
            aarch64-darwin = { file = "arm64-macOS.zip"; hash = "3eaeb3bd10982aecba5dd76158745a4f805afb39ab72a519bba2533c98ce002d"; };
          };
          asset = assets.${pkgs.stdenv.hostPlatform.system};
          pandoc = pkgs.stdenvNoCC.mkDerivation {
            pname = "stencil-pandoc";
            inherit version;
            src = pkgs.fetchurl {
              url = "https://github.com/jgm/pandoc/releases/download/${version}/pandoc-${version}-${asset.file}";
              sha256 = asset.hash;
            };
            nativeBuildInputs = lib.optional pkgs.stdenv.isDarwin pkgs.unzip;
            installPhase = ''
              mkdir -p "$out/bin"
              install -m755 bin/pandoc "$out/bin/pandoc"
            '';
            meta.mainProgram = "pandoc";
          };
        in pkgs.quarto.override { inherit pandoc; extraRPackages = analysisRPackages pkgs; };
      mkFonts = pkgs: pkgs.makeFontsConf {
        fontDirectories = [ pkgs.tex-gyre.heros pkgs.tex-gyre.termes pkgs.lmodern pkgs.dejavu_fonts pkgs.liberation_ttf ];
      };

      reproPackages = pkgs: reprohpc.packages.${pkgs.stdenv.hostPlatform.system};
      reproPython = pkgs: analysis: pkgs.python3.withPackages (ps:
        [ (reproPackages pkgs).reprohpc ps.pytest ] ++ lib.optionals analysis [ ps.numpy ]);
      reproHpcEnv = pkgs:
        let framework = reproPackages pkgs;
            worker = "${framework.worker}/libexec/reprohpc.pyz";
        in {
          REPROHPC_WORKER = worker;
          REPROHPC_PROFILES = "${framework.profiles}/share/reprohpc/profiles";
          # Pinned worker interpreters to stage beside the image archives.
          REPROHPC_WORKER_PYTHON_X86_64 = "${framework.worker-python-x86_64}";
          REPROHPC_WORKER_PYTHON_AARCH64 = "${framework.worker-python-aarch64}";
        };
      # A path input has no Git revision, so the shell reads it from the submodule. A dirty or moved checkout
      # leaves REPROHPC_REVISION unset and ReproHPC names new executions as untracked.
      reprohpcRevisionHook = ''
        unset REPROHPC_REVISION
        reprohpc_root="$(git rev-parse --show-toplevel 2>/dev/null || true)"
        reprohpc_checkout="$reprohpc_root/reprohpc"
        if [ -n "$reprohpc_root" ] && [ -e "$reprohpc_checkout/.git" ]; then
          reprohpc_pinned="$(git -C "$reprohpc_root" ls-tree HEAD reprohpc | awk '{print $3}')"
          reprohpc_head="$(git -C "$reprohpc_checkout" rev-parse HEAD 2>/dev/null || true)"
          if [ -n "$reprohpc_head" ] && [ "$reprohpc_head" = "$reprohpc_pinned" ] \
              && [ -z "$(git -C "$reprohpc_checkout" status --porcelain)" ]; then
            export REPROHPC_REVISION="$reprohpc_head"
          else
            echo "warning: reprohpc differs from the committed submodule; new executions are untracked" >&2
          fi
        fi
      '';
      controllerPackages = pkgs: {
        inherit (reproPackages pkgs) reprohpc worker-python-x86_64 worker-python-aarch64;
        reprohpc-worker = (reproPackages pkgs).worker;
      };
      mkControllerShell = pkgs: pkgs.mkShell ({
        packages = [
          (reproPython pkgs true)
          (reproPackages pkgs).environment-tools
          (mkREnv pkgs) (mkQuarto pkgs) pkgs.fontconfig pkgs.git pkgs.git-lfs pkgs.openssh pkgs.rsync pkgs.curl pkgs.cacert
          pkgs.bashInteractive pkgs.coreutils pkgs.findutils pkgs.gawk pkgs.gnused pkgs.gnugrep pkgs.gnutar pkgs.gzip
          pkgs.zstd
        ] ++ lib.optionals pkgs.stdenv.isLinux [ pkgs.util-linux pkgs.numactl ];
        FONTCONFIG_FILE = mkFonts pkgs;
        LC_ALL = "C";
        shellHook = reprohpcRevisionHook;
      } // reproHpcEnv pkgs);

      # Relatório final da Etapa 3 (report-etapa3/): pdfLaTeX com os pacotes que a classe acmart 2.14 carrega (a classe
      # fica no diretório, gerada da fonte oficial), português, R da análise com rótulo direto e composição de painéis,
      # e as fontes do ACM (Libertine e Biolinum) para as figuras casarem com o texto.
      reportTeX = pkgs: pkgs.texliveSmall.withPackages (ps: with ps; [
        latexmk
        babel babel-portuges hyphen-portuguese preprint pbalance booktabs caption cmap comment doclicense
        draftwatermark environ etoolbox fancyhdr float fontaxes framed geometry graphics hyperref hyperxmp
        ifmtarg iftex inconsolata libertine microtype mweights natbib ncctools newtx refcount setspace
        textcase totpages trimspaces xcolor xkeyval xstring zref
        multirow siunitx
      ]);
      mkReportShell = pkgs: pkgs.mkShell {
        packages = [
          (reportTeX pkgs)
          (pkgs.rWrapper.override { packages = analysisRPackages pkgs ++ (with pkgs.rPackages; [ ggrepel patchwork ]); })
          pkgs.fontconfig pkgs.git pkgs.gnumake pkgs.coreutils pkgs.findutils pkgs.gnused pkgs.gnugrep pkgs.gawk
          pkgs.poppler-utils
        ];
        FONTCONFIG_FILE = pkgs.makeFontsConf {
          fontDirectories = [ pkgs.libertine pkgs.tex-gyre.heros pkgs.lmodern pkgs.dejavu_fonts ];
        };
        LC_ALL = "C.UTF-8";
      };

      # Shell de desenvolvimento. node: só build, execução e testes (nós de computação e contêiner);
      # default: node + análise (R, Quarto e fontes das figuras).
      mkStencilShell = pkgs: { analysis, withReproHpc ? false, profiling ? false }:
        let
          cuda = pkgs.cudaPackages;
          rEnv = mkREnv pkgs;
          fonts = mkFonts pkgs;
        in
        # O GCC do shell é o compatível com o nvcc desta versão do CUDA (backendStdenv).
        (pkgs.mkShell.override { stdenv = cuda.backendStdenv; }) ({
          nativeBuildInputs = [
            cuda.cuda_nvcc cuda.cuda_sanitizer_api cuda.cuda_cuobjdump
            pkgs.cmake pkgs.gnumake (if withReproHpc then reproPython pkgs analysis else pkgs.python3)
          ] ++ lib.optionals analysis [ rEnv (mkQuarto pkgs) ] ++ [
            pkgs.git pkgs.util-linux pkgs.pciutils pkgs.procps pkgs.coreutils pkgs.findutils pkgs.hostname
            pkgs.gawk pkgs.gnused pkgs.gnugrep pkgs.curl pkgs.cacert
          ] ++ lib.optionals analysis [ pkgs.fontconfig ]
            ++ lib.optionals withReproHpc [ (reproPackages pkgs).environment-tools ]
            ++ lib.optionals profiling [ cuda.nsight_compute ];
          buildInputs = [ cuda.cuda_cudart cuda.cuda_cccl cuda.cuda_nvml_dev ];

          STENCIL_ENV_TAG = "nix";  # applications/build.sh usa build/<arch>-sm<cc>-nix

          shellHook = ''
            # O driver NVIDIA (libcuda, libnvidia-ml) vem do hospedeiro, pois precisa casar com o módulo do
            # kernel. Só essas bibliotecas entram no LD_LIBRARY_PATH, por um diretório de links, para não
            # misturar a glibc do sistema com a do Nix. Fora do NixOS, o ldconfig do hospedeiro as localiza; em
            # contêiner, os diretórios em que o CDI (Podman), o --nv (Apptainer) ou o runtime NVIDIA as montam.
            stencil_drv="''${XDG_CACHE_HOME:-$HOME/.cache}/gpu-stencil-precision-analysis/host-driver-$(uname -m)"
            stencil_src=""
            for d in /run/opengl-driver/lib $( (ldconfig -p 2>/dev/null || /sbin/ldconfig -p 2>/dev/null) \
                | awk '/libcuda\.so\.1 /{print $NF}' | xargs -r -n1 dirname ) \
                /.singularity.d/libs /usr/lib/x86_64-linux-gnu /usr/lib/aarch64-linux-gnu /usr/lib64 /usr/lib \
                /usr/local/nvidia/lib64; do
              if [ -e "$d/libcuda.so.1" ]; then stencil_src="$d"; break; fi
            done
            if [ -n "$stencil_src" ]; then
              mkdir -p "$stencil_drv"
              find "$stencil_drv" -maxdepth 1 -type l -delete
              for f in "$stencil_src"/libcuda.so* "$stencil_src"/libnvidia-*.so*; do
                [ -e "$f" ] && ln -sf "$f" "$stencil_drv/"
              done
              export LD_LIBRARY_PATH="$stencil_drv''${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
              export STENCIL_HOST_DRIVER_DIR="$stencil_src"
            else
              echo "aviso: driver NVIDIA do hospedeiro não encontrado (libcuda.so.1); a GPU não estará acessível" >&2
            fi
            export LC_ALL=C
            echo "ambiente Nix: CUDA ${cuda.cudaMajorMinorVersion}, $(cmake --version | head -1)${
              lib.optionalString analysis ", R $(Rscript -e 'cat(as.character(getRversion()))')"
            }, driver em ''${STENCIL_HOST_DRIVER_DIR:-?}" >&2
          '' + lib.optionalString withReproHpc reprohpcRevisionHook;
        } // lib.optionalAttrs analysis {
          FONTCONFIG_FILE = fonts;
        }
          // lib.optionalAttrs withReproHpc (reproHpcEnv pkgs));

      # Imagem OCI do shell node para nós sem Nix (PCAD: Podman; também Apptainer/Singularity), DEC-018. Ao
      # iniciar, carrega o ambiente CUDA; em jobs ReproHPC, o worker empacotado é montado pelo adaptador. Carrega
      # as variáveis da derivação do shell (de um
      # arquivo na imagem, com aspas de shell: o Apptainer não aceita valores multilinha no Env do OCI), o setup
      # do stdenv processa as dependências declaradas (PATH, CMake, flags do compilador) e o shellHook localiza o
      # driver do hospedeiro; então executa o comando dado (sem comando: bash interativo). O carregador dinâmico
      # no caminho padrão permite executar o nvidia-smi do hospedeiro, montado pelo CDI/--nv, com a glibc da imagem.
      mkImage = pkgs: shell: tagSuffix:
        let
          system = pkgs.stdenv.hostPlatform.system;
          tag = "nixpkgs-${nixpkgs.shortRev or "unknown"}${tagSuffix}";
          fhsLoader = { x86_64-linux = "lib64/ld-linux-x86-64.so.2"; aarch64-linux = "lib/ld-linux-aarch64.so.1"; }.${system};
          drvEnv = pkgs.devShellTools.unstructuredDerivationInputEnv { inherit (shell) drvAttrs; }
            // pkgs.devShellTools.derivationOutputEnv { outputList = shell.outputs; outputMap = shell; }
            // {
              STENCIL_ENV_TAG = "nix-oci";  # build/<arch>-sm<cc>-nix-oci: caminhos do contêiner, cache CMake próprio
              STENCIL_IMAGE = image;
            };
          shellEnv = pkgs.writeText "stencil-shell-env" (lib.concatStrings (lib.mapAttrsToList
            (n: v: "export ${n}=${lib.escapeShellArg v}\n")
            (lib.filterAttrs (n: _: builtins.match "[A-Za-z_][A-Za-z0-9_]*" n != null) drvEnv)));
          image = "gpu-stencil-env:${tag}";
          entrypoint = pkgs.writeScript "stencil-entrypoint" ''
            #!${pkgs.bashInteractive}/bin/bash
            args=("$@"); set --
            unset PATH
            source ${shellEnv}
            dontAddDisableDepTrack=1
            noDumpEnvVars=1  # o setup gravaria $NIX_BUILD_TOP/env-vars; numa imagem SIF a raiz é só leitura
            source "$stdenv/setup"
            # Depois das ferramentas do Nix, os diretórios em que o runtime monta as do driver (nvidia-smi).
            PATH="${pkgs.bashInteractive}/bin:$PATH:/usr/local/nvidia/bin:/usr/bin:/bin"
            set +eu
            runHook shellHook
            unset NIX_ENFORCE_PURITY
            shopt -u nullglob
            if [ ''${#args[@]} -eq 0 ]; then exec bash -i; fi
            exec "''${args[@]}"
          '';
          # Só valores simples no Env do OCI; o Apptainer substitui HOME e TMPDIR pelos do usuário.
          env = {
            HOME = "/build"; TMPDIR = "/tmp"; TEMPDIR = "/tmp"; TMP = "/tmp"; TEMP = "/tmp";
            NIX_BUILD_TOP = "/build"; NIX_STORE = builtins.storeDir; NIX_BUILD_CORES = "0";
            SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
            STENCIL_IMAGE = image;
          };
        in
        pkgs.dockerTools.streamLayeredImage {
          name = "gpu-stencil-env";
          inherit tag;
          contents = [ pkgs.dockerTools.binSh pkgs.dockerTools.usrBinEnv pkgs.dockerTools.fakeNss
                       pkgs.dockerTools.caCertificates ];
          # stencil-env: o ponto de entrada num caminho fixo (apptainer exec <sif> stencil-env <comando>).
          extraCommands = ''
            mkdir -p "$(dirname ${fhsLoader})" usr/local/bin tmp build work
            ln -s ${pkgs.stdenv.cc.bintools.dynamicLinker} ${fhsLoader}
            ln -s ${entrypoint} usr/local/bin/stencil-env
            chmod 1777 tmp build work
          '';
          config = {
            Entrypoint = [ "${entrypoint}" ];
            Env = lib.mapAttrsToList (n: v: "${n}=${v}") env;
            WorkingDir = "/work";
            Labels = {
              "org.opencontainers.image.title" = "gpu-stencil-env";
              "org.opencontainers.image.description" = "Ambiente de build e execução do gpu-stencil-precision-analysis (flake .#node)";
              "org.opencontainers.image.revision" = nixpkgs.rev or "unknown";
            };
          };
        };
    in {
      devShells = forAllSystems (pkgs: {
        default = mkStencilShell pkgs { analysis = true; withReproHpc = true; };
        node = mkStencilShell pkgs { analysis = false; withReproHpc = true; };
        controller = mkControllerShell pkgs;
        report = mkReportShell pkgs;
      }) // forDarwinSystems (pkgs: {
        default = mkControllerShell pkgs;
        controller = mkControllerShell pkgs;
        report = mkReportShell pkgs;
      });
      # Locked CUDA image recipe consumed by reprohpc image build.
      packages = forAllSystems (pkgs: (controllerPackages pkgs) // {
        container = mkImage pkgs (mkStencilShell pkgs { analysis = false; }) "";
        profiling-container = mkImage pkgs (mkStencilShell pkgs { analysis = false; profiling = true; }) "-profiling";
      }) // forDarwinSystems controllerPackages;
      # `nix flake check`: the GPU-free suites (runner and analysis) and the reproduction of the generated designs.
      checks = forAllSystems (pkgs: {
        study = pkgs.runCommand "stencil-study-checks" {
          nativeBuildInputs = [ (reproPython pkgs true) (mkREnv pkgs) (mkQuarto pkgs) pkgs.git pkgs.fontconfig pkgs.bash
                                pkgs.coreutils pkgs.findutils pkgs.gnused pkgs.gawk pkgs.gnugrep
                                pkgs.git-lfs pkgs.gnutar pkgs.zstd ];
          FONTCONFIG_FILE = mkFonts pkgs;
          LC_ALL = "C";
        } ''
          cp -r ${self} source
          chmod -R u+w source
          cd source
          export GIT_CONFIG_GLOBAL="$TMPDIR/empty-git-config"
          export XDG_CACHE_HOME="$TMPDIR/stencil-cache"
          export XDG_DATA_HOME="$TMPDIR/stencil-data"
          git init -q
          python3 -m pytest -q -p no:cacheprovider tests/runner tests/analysis
          for spec in experiments/*/experiment.json validations/*/experiment.json; do
            if test -f "$spec" && grep -q '"generator"' "$spec"; then
              reprohpc experiment design "$(dirname "$spec")" > /dev/null
            fi
          done
          touch "$out"
        '';
      });
    };
}
