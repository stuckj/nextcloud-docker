# nextcloud-docker

The official [Nextcloud](https://hub.docker.com/_/nextcloud) fpm image, rebuilt on the newest
PHP patch release, with extra dependencies baked in:

- `ffmpeg`, for the [Memories](https://apps.nextcloud.com/apps/memories) app.

```yaml
image: ghcr.io/<owner>/nextcloud-docker:35-fpm
```

## Tags

The same fpm tags the official image publishes, for every major it still builds: for example
`35.0.2-fpm`, `35.0-fpm`, `35-fpm`, `fpm` (latest), and `stable-fpm` / `production-fpm`.
Only linux/amd64 is built.

## How it is built

Each image is built from the official [nextcloud/docker](https://github.com/nextcloud/docker)
Dockerfile for that version, with the PHP base image (`php:<minor>-fpm-trixie`) freshly pulled,
and then `Dockerfile` here is layered on top. The PHP minor version is whatever upstream uses;
only the patch level is newer when upstream has not rebuilt yet.

A build fails, and nothing is pushed, if the image's PHP is not the latest release of its minor
version on php.net. That happens briefly when php.net announces a release before the `php`
Docker image is rebuilt; the next check picks it up.

## When it builds

The workflow checks hourly and rebuilds only the versions whose inputs changed: the upstream
Dockerfile directory, the PHP base image digest, this repo's `Dockerfile` or `build.sh`, or the
tag list. The inputs are stored as a label on each pushed image, so there is no other state.
Pushes to `main` run the same check.

To build by hand, run the **build** workflow from the Actions tab. By default it rebuilds every
tag; untick *force* to rebuild only what changed.

Locally, with Docker: `PUSH=0 ./build.sh <nextcloud/docker checkout>/35/fpm local/nextcloud-docker '{}' 35-fpm`.
