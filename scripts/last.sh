#!/bin/sh
# 18.12: put back the PREVIOUS RUN's copy of a generated file (kept in the Actions cache, folder .last),
# and read the live site only when there is no such copy.
# Why: the live site is behind a CDN that keeps a file up to 10 minutes (cache-control: max-age=600; a query
# string or no-cache does not get past it). A run 10 minutes after a deploy could read the copy from BEFORE
# that deploy and publish it again: on 18.12 alerts.json built at 09:16 UTC was replaced by the one of 08:16.
# usage, from the repository root: sh scripts/last.sh FILE   (writes site/FILE; fails when there is neither)
f="$1"
if [ -s ".last/$f" ]; then
  cp ".last/$f" "site/$f"
else
  curl -fsS "https://dimana200.github.io/avtoban-alert-bg/$f" -o "site/$f"
fi
