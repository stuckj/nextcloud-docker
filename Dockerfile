# Layered on an image built from the official nextcloud/docker Dockerfile (see build.sh),
# so the PHP underneath is whatever php:<minor>-<variant> pointed at when the base was built.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}

# ffmpeg/ffprobe for the Memories app (video transcoding and thumbnails).
RUN set -ex; \
    apt-get update; \
    apt-get install -y --no-install-recommends ffmpeg; \
    apt-get dist-clean
