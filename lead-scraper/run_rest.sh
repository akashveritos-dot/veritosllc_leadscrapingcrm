python -W ignore -u discover.py & D=$!
while kill -0 $D 2>/dev/null; do python -W ignore crawl.py 2>&1 | grep done; sleep 15; done
python -W ignore crawl.py 2>&1 | tail -2
