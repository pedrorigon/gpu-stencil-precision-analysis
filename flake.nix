{
  description = "gpu-stencil-precision-analysis: ambiente de software fixado (CUDA, CMake, Python, R, pandoc, fontes)";

  # Versões exatas em flake.lock: atualizar só com `nix flake update`, registrando a mudança em docs/06 (DEC-018).
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

  outputs = { self, nixpkgs }:
    let
      lib = nixpkgs.lib;
      systems = [ "x86_64-linux" "aarch64-linux" ];  # tupi (x86_64) e grace (aarch64) no PCAD
      # Software não livre permitido apenas para o toolkit CUDA (EULA da NVIDIA).
      isCuda = pkg: lib.any (p: lib.hasPrefix p (lib.getName pkg)) [ "cuda" "libnv" ];
      forAllSystems = f: lib.genAttrs systems (system: f (import nixpkgs {
        inherit system;
        config.allowUnfreePredicate = isCuda;
      }));
    in {
      devShells = forAllSystems (pkgs:
        let
          cuda = pkgs.cudaPackages;
          rEnv = pkgs.rWrapper.override {
            packages = with pkgs.rPackages; [
              dplyr tidyr readr purrr stringr ggplot2 scales jsonlite knitr rmarkdown digest
            ];
          };
          # Fontes dos gráficos (analysis/theme_article.R): as mesmas em qualquer máquina.
          fonts = pkgs.makeFontsConf {
            fontDirectories = [ pkgs.tex-gyre.heros pkgs.tex-gyre.termes pkgs.lmodern pkgs.dejavu_fonts ];
          };
        in {
          # O GCC do shell é o compatível com o nvcc desta versão do CUDA (backendStdenv).
          default = (pkgs.mkShell.override { stdenv = cuda.backendStdenv; }) {
            nativeBuildInputs = [
              cuda.cuda_nvcc cuda.cuda_sanitizer_api cuda.cuda_cuobjdump
              pkgs.cmake pkgs.gnumake pkgs.python3 rEnv pkgs.pandoc
              pkgs.git pkgs.util-linux pkgs.pciutils pkgs.procps pkgs.coreutils pkgs.findutils
              pkgs.gawk pkgs.gnused pkgs.gnugrep pkgs.curl pkgs.cacert pkgs.fontconfig
            ];
            buildInputs = [ cuda.cuda_cudart cuda.cuda_cccl cuda.cuda_nvml_dev ];

            FONTCONFIG_FILE = fonts;
            STENCIL_ENV_TAG = "nix";  # environment/build.sh usa build/<arch>-sm<cc>-nix

            shellHook = ''
              # O driver NVIDIA (libcuda, libnvidia-ml) vem do hospedeiro, pois precisa casar com o módulo do
              # kernel. Só essas bibliotecas entram no LD_LIBRARY_PATH, por um diretório de links, para não
              # misturar a glibc do sistema com a do Nix.
              stencil_drv="''${XDG_CACHE_HOME:-$HOME/.cache}/gpu-stencil-precision-analysis/host-driver-$(uname -m)"
              stencil_src=""
              for d in /run/opengl-driver/lib $( (ldconfig -p 2>/dev/null || /sbin/ldconfig -p 2>/dev/null) \
                  | awk '/libcuda\.so\.1 /{print $NF}' | xargs -r -n1 dirname ); do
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
              echo "ambiente Nix: CUDA ${cuda.cudaMajorMinorVersion}, $(cmake --version | head -1), R $(Rscript -e 'cat(as.character(getRversion()))'), driver em ''${STENCIL_HOST_DRIVER_DIR:-?}" >&2
            '';
          };
        });
    };
}
