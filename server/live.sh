# Puts a merged change live. The server runs it as root in this repository's folder, with the old and the new commit, when main has moved.
# The review address itself (inbox/nginx-location.conf) is part of the web server's own file, and a change there goes in by hand.
install -m 644 server/live.cron /etc/cron.d/a2areviews-site
python3 tools/build_site.py /srv/a2areviews/site
if ! git diff --quiet "$1" "$2" -- inbox; then
    install -m 644 inbox/a2areviews-inbox.service /etc/systemd/system/
    systemctl daemon-reload
    systemctl restart a2areviews-inbox
    curl --fail --silent --retry 9 --retry-all-errors --retry-delay 1 --unix-socket /run/a2areviews-inbox/review.sock -o /dev/null http://localhost/
fi
