# Toolchain for Mind OS in Blood. Blood is pinned: it is pre-alpha and breaks between releases.
FROM debian:trixie-slim
ARG BLOOD_VERSION=0.0.28
ARG BLOOD_SHA256=6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates clang-19 curl dosfstools exfatprogs git libc6-dev lld-19 llvm-19 make mtools musl-dev ntfs-3g ovmf \
      python3 python3-pil python3-pytest python3-rich qemu-system-x86 \
 && rm -rf /var/lib/apt/lists/* \
 && ln -s /usr/bin/lld-link-19 /usr/local/bin/lld-link \
 && ln -s /usr/bin/ld.lld-19 /usr/local/bin/ld.lld \
 && ln -s /usr/bin/clang-19 /usr/local/bin/clang \
 && ln -s /usr/bin/llvm-objdump-19 /usr/local/bin/llvm-objdump
RUN curl -fsSL -o /tmp/blood.tgz \
      "https://github.com/anomalyco/blood/releases/download/v${BLOOD_VERSION}/blood-${BLOOD_VERSION}-linux-x86_64.tar.gz" \
 && echo "${BLOOD_SHA256}  /tmp/blood.tgz" | sha256sum -c - \
 && mkdir -p /opt/blood && tar -xzf /tmp/blood.tgz -C /opt/blood --no-same-owner \
 && chmod -R a+rX /opt/blood && rm /tmp/blood.tgz
ENV PATH=/opt/blood:/usr/local/bin:/usr/bin:/usr/sbin:/bin
