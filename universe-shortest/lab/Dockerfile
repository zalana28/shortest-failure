FROM docker.io/library/postgres@sha256:13549a9e842d6c688c77087e518976f54fa998fb961eeb642e9f86ff0af27caa AS build
RUN set -eux; find /usr -type f -o -type l |LC_ALL=C sort >/tmp/original; \
    apt-get update -qq; DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3 iproute2 redis-server redis-tools >/dev/null; \
    find /usr -type f -o -type l |LC_ALL=C sort >/tmp/updated; \
    LC_ALL=C comm -13 /tmp/original /tmp/updated |grep -E '^/usr/(s?bin|lib)/' |grep -v __pycache__ |tar -czf /tools.tgz --files-from=-
FROM scratch
COPY --from=build /tools.tgz /tools.tgz
