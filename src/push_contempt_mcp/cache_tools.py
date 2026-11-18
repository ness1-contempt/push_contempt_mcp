"""Emptying the site's caches after a write, so the change shows up online.

Called by every tool that writes something visible on the site (price, description,
SEO, publication) and by `purga_cache_sito`.

1. **On any site**: the plugin's `POST /cache/svuota` route (includes/Rest/CacheController.php)
   empties WordPress's object cache and then, if LiteSpeed Cache is installed, the page
   cache. It runs inside the site, during a real HTTP request, so it works on any hosting.
2. **Only in the ols-docker-env development environment** (`PUSH_CONTEMPT_CACHE_DOCKER=1`):
   OpenLiteSpeed keeps a server-level page cache on disk that survives the normal purge, so
   after the plugin's purge Redis is flushed and the on-disk cache deleted, with a restart
   of the container. ORDER MATTERS: Redis (object cache) first, then the page cache;
   the other way round a request in between fills the page cache again with stale data.

It never raises: the write that asked for the purge has succeeded anyway, a failure here
only shows up as `cache_purgata: false` with `errore_cache`.
"""

import logging
import os
import subprocess

import requests

from push_contempt_mcp import rest

logger = logging.getLogger(__name__)

CONTAINER_LITESPEED = os.environ.get("LITESPEED_CONTAINER", "litespeed")
CONTAINER_REDIS = os.environ.get("REDIS_CONTAINER", "ols-docker-env-redis-1")
CACHEDATA_PATH = "/usr/local/lsws/cachedata"


def _docker_attivo() -> bool:
    return os.environ.get("PUSH_CONTEMPT_CACHE_DOCKER") == "1"


def _svuota_dal_plugin() -> list[str]:
    """The caches the plugin emptied (e.g. ["object_cache", "litespeed"])."""
    risposta = rest.post("cache/svuota", timeout=30)
    risposta.raise_for_status()
    return list(risposta.json().get("cache", []))


def _svuota_con_docker() -> None:
    """Development environment only: Redis first, then the on-disk page cache + restart."""
    for comando, attesa in (
        (["docker", "exec", CONTAINER_REDIS, "redis-cli", "FLUSHALL"], 30),
        (["docker", "exec", CONTAINER_LITESPEED, "sh", "-c", f"rm -rf {CACHEDATA_PATH}/*"], 30),
        (["docker", "restart", CONTAINER_LITESPEED], 60),
    ):
        subprocess.run(comando, check=True, capture_output=True, timeout=attesa)


def purga_cache() -> dict:
    """Empty the site's caches; see the module docstring. Returns `cache_purgata` and the list
    of `cache_svuotate`, or `errore_cache` if something failed."""
    svuotate: list[str] = []
    try:
        svuotate += _svuota_dal_plugin()
        if _docker_attivo():
            _svuota_con_docker()
            svuotate.append("docker_ols")
    except requests.RequestException as errore:
        logger.warning("Cache purge failed: %s", errore)
        return {"cache_purgata": False, "errore_cache": rest.dettaglio(errore)}
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError) as errore:
        logger.warning("Cache purge failed: %s", errore)
        return {"cache_purgata": False, "cache_svuotate": svuotate, "errore_cache": str(errore)}
    return {"cache_purgata": True, "cache_svuotate": svuotate}
