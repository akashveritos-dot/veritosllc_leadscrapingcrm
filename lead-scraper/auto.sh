# Background collector: retries the map server, visits new sites, rebuilds leads.tsv. Stops when all areas are done or after ~5 hours.
for i in $(seq 1 60); do
  python -W ignore -u fast.py; python -W ignore crawl.py | tail -1; python build.py | sed -n 2p; date
  python - <<'P' && break
import glob,sys; sys.exit(0 if len(glob.glob('nw_*.json'))>=38 else 1)
P
  sleep 120
done
