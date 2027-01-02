# The files of the Linux guest: BASE.SQF, one more image for every option, and DATA.IMG for what changes.
# Built by `python run.py --linux-guest`. Every download is pinned: images and files by their hash, Debian by a day.
ARG DEBIAN=debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
ARG NODE=node:24-trixie-slim@sha256:fc3d17e5f2086c620cceb5410af6a7b1e44e6e3079865fbd991101784c896fe6
ARG HOMEASSISTANT=ghcr.io/home-assistant/home-assistant:2026.12.4@sha256:c3df3045f5b54ba0d889fe0f584284fb0c0feb249e2cfd93c1908e831d6cbfea
ARG GROCY=ghcr.io/hassio-addons/grocy/amd64:0.26.5@sha256:e524b73f5a88c817dd400bdeddad2e1c6bacbd236a09a7db8af0e87c27384004

FROM ${DEBIAN} AS debian
ARG DAY=20261231T000000Z
RUN printf 'Types: deb\nURIs: http://snapshot.debian.org/archive/debian/%s\nSuites: trixie trixie-updates\nComponents: main\nSigned-By: /usr/share/keyrings/debian-archive-keyring.pgp\n\nTypes: deb\nURIs: http://snapshot.debian.org/archive/debian-security/%s\nSuites: trixie-security\nComponents: main\nSigned-By: /usr/share/keyrings/debian-archive-keyring.pgp\n' "$DAY" "$DAY" > /etc/apt/sources.list.d/debian.sources \
 && printf 'Acquire::Check-Valid-Until "false";\nAcquire::Retries "5";\nAPT::Install-Recommends "false";\n' > /etc/apt/apt.conf.d/10bloodos \
 && apt-get update

FROM ${NODE} AS nodered
WORKDIR /opt/nodered
COPY nodered/package.json nodered/package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts --no-audit --no-fund

FROM ${NODE} AS home-nodes
WORKDIR /nodes
COPY home/package.json home/package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts --no-audit --no-fund

FROM debian AS base
RUN apt-get install -y busybox ca-certificates cage curl dbus e2fsprogs fontconfig fonts-dejavu-core fonts-noto-color-emoji \
      iproute2 iputils-ping less libstdc++6 libatomic1 nano nftables procps seatd sudo udev xkb-data \
 && rm -rf /var/lib/apt/lists/* /var/cache/* /var/log/* /usr/share/man/* \
 && find /usr/share/doc -type f ! -name copyright -delete
COPY --from=nodered /usr/local/bin/node /usr/local/bin/node
COPY --from=nodered /usr/local/lib/node_modules /usr/local/lib/node_modules
COPY --from=nodered /opt/nodered /opt/nodered
COPY --from=nodered /usr/local/LICENSE /usr/share/doc/nodejs/copyright
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && groupadd -r -g 991 nodered && groupadd -r -g 900 hass && groupadd -r -g 901 grocy && groupadd -r -g 902 login \
 && useradd -r -u 996 -g nodered -G login -d /var/lib/nodered -s /usr/sbin/nologin nodered \
 && useradd -r -u 900 -g hass -G login -d /var/lib/homeassistant -s /usr/sbin/nologin hass \
 && useradd -r -u 901 -g grocy -d /var/lib/grocy -s /usr/sbin/nologin grocy \
 && useradd -m -s /bin/bash blood && useradd -m -s /usr/sbin/nologin -G video,input screen \
 && echo 'blood ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/blood && chmod 440 /etc/sudoers.d/blood \
 && install -d -o nodered -g nodered -m 700 /var/lib/nodered && install -d /layers /var/cache /var/log \
 && ln -sf /bin/busybox /sbin/init && passwd -l root >/dev/null
COPY files/ /
# The numbers are fixed, as files of the user belong to them. rc reads these lists.
RUN for list in passwd group; do grep -E "^(nodered|hass|grocy|login|blood|screen):" /etc/$list > /opt/bloodos/$list; done

FROM base AS chromium
RUN apt-get update && apt-get install -y chromium chromium-sandbox

# For linux/check/run only.
FROM chromium AS check
# The browser of the guest has no developer tools; Puppeteer works with them.
RUN rm -r /etc/chromium/policies
WORKDIR /check
COPY check/package.json check/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY check/check.js check/home.js ./

# The official images as plain folders. Left out: what only their own start uses, and tables for debugging the web pages.
FROM ${HOMEASSISTANT} AS homeassistant
FROM ${GROCY} AS grocy
FROM debian AS ingress
ARG INGRESS=6c88cc7f257debf54d1fb4fd3851d48d087a38a5
ARG INGRESS_SHA256=b0be3cb73d1e802a530ea33c4c63acbc01cdab45083668536ee91752df2ba94a
RUN apt-get install -y ca-certificates curl
RUN curl -fsSLo /ingress.tar.gz https://codeload.github.com/lovelylain/hass_ingress/tar.gz/$INGRESS \
 && echo "$INGRESS_SHA256  /ingress.tar.gz" | sha256sum -c - && mkdir /src && tar -xzf /ingress.tar.gz -C /src --strip-components=1 \
 && cp /src/LICENSE /src/custom_components/ingress/
FROM base AS home
COPY --from=homeassistant / /opt/homeassistant/
COPY --from=grocy / /opt/grocy/
COPY home/ /opt/bloodos/home/
COPY --from=ingress /src/custom_components/ingress /opt/bloodos/home/ingress
COPY --from=home-nodes /nodes /opt/bloodos/home/nodes
RUN cd /opt/bloodos/home && rm package.json package-lock.json && mkdir -p /opt/homeassistant/bloodos /opt/homeassistant/config /opt/grocy/bloodos /opt/grocy/data /opt/grocy/shared \
 && rm -rf /opt/homeassistant/package /opt/homeassistant/command /opt/homeassistant/init /opt/grocy/package /opt/grocy/command /opt/grocy/init \
 && find /opt/homeassistant/usr/local/lib /opt/grocy/var/www -name '*.map' -type f -delete

FROM base AS rust
RUN apt-get update && apt-get install -y rustc cargo gcc libc6-dev

FROM debian AS ladybird-files
ARG LADYBIRD=2026.53.1
ARG LADYBIRD_SHA256=d2ed57842f116037c9009bb205bc0153a6bb4aa241362e04ce22238d80bbab1e
RUN apt-get install -y ca-certificates curl
RUN curl -fsSLo /ladybird https://download.ladybird.org/linux/$LADYBIRD/ladybird-$LADYBIRD-Linux-x86_64.AppImage \
 && echo "$LADYBIRD_SHA256  /ladybird" | sha256sum -c - && chmod +x /ladybird && cd /opt && /ladybird --appimage-extract >/dev/null \
 && mv squashfs-root ladybird && chmod -R a+rX ladybird
FROM base AS ladybird
# What the AppImage expects to find on every desktop.
RUN apt-get update && apt-get install -y libgl1-mesa-dri libopengl0 libpipewire-0.3-0t64 libwayland-egl1
COPY --from=ladybird-files /opt/ladybird /opt/ladybird

# What an option adds to the base. Its package lists stay out: two options would each bring their own.
FROM debian AS tools
RUN apt-get install -y e2fsprogs rsync squashfs-tools
FROM tools AS pack
COPY pack.sh /pack.sh
RUN --mount=from=base,target=/base sh /pack.sh base
RUN --mount=from=base,target=/base --mount=from=ladybird,target=/new sh /pack.sh ladybird
RUN --mount=from=base,target=/base --mount=from=chromium,target=/new sh /pack.sh chromium
RUN --mount=from=base,target=/base --mount=from=rust,target=/new sh /pack.sh rust
RUN --mount=from=base,target=/base --mount=from=home,target=/new sh /pack.sh home
RUN sh /pack.sh data

FROM scratch
COPY --from=pack /out/ /
