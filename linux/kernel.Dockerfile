# The guest's kernel. Built apart from the files, because it changes far less often.
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS build
RUN apt-get update && apt-get install -y --no-install-recommends bc bison ca-certificates curl flex gcc libc6-dev \
      libelf-dev libssl-dev make perl python3 xz-utils
ARG VERSION=6.18.71
ARG SHA256=d11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536
RUN curl -fsSLo /linux.tar.xz https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-$VERSION.tar.xz \
 && echo "$SHA256  /linux.tar.xz" | sha256sum -c - && mkdir /src && tar -xJf /linux.tar.xz -C /src --strip-components=1
WORKDIR /src
COPY kernel.config /kernel.config
ENV KBUILD_BUILD_USER=blood KBUILD_BUILD_HOST=bloodos KBUILD_BUILD_TIMESTAMP=2027-01-01
RUN make -s allnoconfig && scripts/kconfig/merge_config.sh -m .config /kernel.config >/dev/null && make -s olddefconfig \
 && grep -E '^CONFIG_[A-Z0-9_]+=' /kernel.config | while read -r line; do case $line in \
      *=n) ! grep -q "^${line%=n}=" .config || echo "not off: $line" ;; *) grep -qxF "$line" .config || echo "missing: $line" ;; \
    esac; done > /wrong && cat /wrong && test ! -s /wrong
RUN make -s -j"$(nproc)" bzImage
FROM scratch
COPY --from=build /src/arch/x86/boot/bzImage /VMLINUZ
COPY --from=build /src/.config /kernel.config.full
