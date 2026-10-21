#!/bin/bash
# Build one Nextcloud variant from an upstream nextcloud/docker directory on a freshly pulled
# PHP base, add the extra dependencies, verify PHP is the newest patch of its minor, and push.
#
# Usage: build.sh <upstream-dir> <image-repo> <inputs-label> <tag>...
#   e.g. build.sh upstream/35/fpm ghcr.io/owner/nextcloud-docker '{}' 35.0.2-fpm 35.0-fpm 35-fpm fpm
# Env:   PUSH=0 to build and verify without pushing.
#        SOURCE_URL to set org.opencontainers.image.source (links a GHCR package to its repo).
set -euo pipefail

usage="usage: build.sh <upstream-dir> <image-repo> <inputs-label> <tag>..."
context="${1:?$usage}"
image_repo="${2:?$usage}"
inputs="${3:?$usage}"
shift 3
[ $# -gt 0 ] || { echo "$usage" >&2; exit 1; }
tags=("$@")
PUSH="${PUSH:-1}"

here="$(cd "$(dirname "$0")" && pwd)"
php_minor="$(sed -n 's/^FROM php:\([0-9]*\.[0-9]*\)-.*/\1/p' "$context/Dockerfile")"
image="$image_repo:${tags[0]}"

labels=(--label "nextcloud-docker.inputs=$inputs")
if [ -n "${SOURCE_URL:-}" ]; then
    labels+=(--label "org.opencontainers.image.source=$SOURCE_URL")
fi

base_tag="nextcloud-base:${tags[0]}"
# The upstream Dockerfile downloads extensions from pecl.php.net, which fails intermittently.
for attempt in 1 2 3; do
    docker build --pull -t "$base_tag" "$context" && break
    [ "$attempt" -lt 3 ] || exit 1
    echo "upstream build failed (attempt $attempt), retrying in 3 minutes" >&2
    sleep 180
done
docker build --build-arg "BASE_IMAGE=$base_tag" "${labels[@]}" -t "$image" "$here"

latest_php="$(curl -fsS "https://www.php.net/releases/index.php?json&version=$php_minor" \
    | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["version"])')"
built_php="$(docker run --rm --entrypoint php "$image" -r 'echo PHP_VERSION;')"
echo "$image: PHP $built_php, latest PHP $php_minor is $latest_php"

# php.net can announce a release before the php Docker image is rebuilt; fail rather than push stale PHP.
if [ "$built_php" != "$latest_php" ]; then
    echo "PHP in image ($built_php) is not the latest $php_minor release ($latest_php)" >&2
    exit 1
fi
docker run --rm --entrypoint ffmpeg "$image" -version | head -n 1

for t in "${tags[@]:1}"; do
    docker tag "$image" "$image_repo:$t"
done
if [ "$PUSH" = 1 ]; then
    for t in "${tags[@]}"; do
        docker push "$image_repo:$t"
    done
fi
