## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Rename one Obico site and point the stored media links that use its host
at another host.

Obico builds every full link (timelapses, snapshots, links in emails and
Pushover messages) from the alphabetically first site domain, and stores
media links with that host in them. Renaming the site changes the links made
from now on; this also rewrites the links already stored. Run it inside the
web container through Django's shell, reading this file on standard input:

    docker compose exec -T -e OLD_SITE=100.82.83.80:3334 \
        -e NEW_SITE=agirard-gpu.tailde5491.ts.net:3334 \
        -e NEW_HOST=192.168.86.87:3334 \
        web python manage.py shell < relink_media_host.py

Environment:
    OLD_SITE (str): site domain to rename; links with this host are rewritten
    NEW_SITE (str): new domain for that site
    NEW_HOST (str): host:port the rewritten links use
    APPLY    (str): 1 to write the changes; anything else only reports them

Restart the web and tasks containers after applying: each process caches the
first site.
'''
import os
from urllib.parse import urlparse

from django.contrib.sites.models import Site
from django.db import transaction

from app.models.syndicate_models import SiteSyndicate
from lib.media_urls import MEDIA_URL_FIELDS, transform_urls_on_model


def rehost(url, old, new):
    '''
    Replace the host of one link.

    Args:
        url (str): stored link
        old (str): host:port to replace
        new (str): host:port to put in its place

    Returns:
        str: the link with its host replaced, or unchanged if it has another host.
    '''
    p = urlparse(url)
    return p._replace(netloc=new).geturl() if p.netloc == old else url


def first_domain(rename=None):
    '''
    The domain Obico builds full links from: the base syndicate's first site
    by domain.

    Args:
        rename (tuple): (old, new) domain to assume renamed, for a dry run

    Returns:
        str: that domain.
    '''
    doms = SiteSyndicate.objects.filter(syndicate__name='base').values_list('site__domain', flat=True)
    doms = [rename[1] if rename and d == rename[0] else d for d in doms]
    return sorted(doms)[0]


def main():
    old_site = os.environ['OLD_SITE']
    new_site = os.environ['NEW_SITE']
    new_host = os.environ['NEW_HOST']
    apply    = os.environ.get('APPLY') == '1'
    verb     = 'changed' if apply else 'would change'

    print(f'first site now: {first_domain()}')
    with transaction.atomic():
        sites = Site.objects.filter(domain=old_site)
        if not sites.exists():
            print(f'no site "{old_site}"; nothing done')
            return
        if apply:
            sites.update(domain=new_site, name=new_site)
        print(f'site "{old_site}" -> "{new_site}": {verb}')
        total = 0
        for model, fields in MEDIA_URL_FIELDS:
            n = transform_urls_on_model(model, fields, lambda u: rehost(u, old_site, new_host), save=apply)
            print(f'{model.__name__}: {n} links {verb}')
            total += n
    after = first_domain() if apply else first_domain((old_site, new_site))
    print(f'{total} links {verb} to http://{new_host}/...; first site {"now" if apply else "would be"}: {after}')
    if not apply:
        print('dry run: nothing written; run again with -e APPLY=1 to write')


main()
