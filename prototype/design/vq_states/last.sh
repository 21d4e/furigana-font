# once, for the two decided candidates: the final test, and the time in a real Chromium (nothing else may run)
V=/dev/shm/v10; S=/tmp/claude-0/s/437494147947/scratchpad; R=$S/ruby-wt; cd /home/user/furigana-font/prototype
CODE=$R .venv/bin/python design/final_score.py $V/final/gold-checked.json $V/final/read.json default=$V/m11.ttf mixed-vq=$V/vq-m.ttf ml-now=$V/gn-d.ttf ml-vq=$V/vq-g.ttf > $V/final/scores-vq.txt 2>&1
cd $R; for p in "$V/m11.ttf $V/vq-m.ttf" "$V/gn-d.ttf $V/vq-g.ttf"; do echo "== $p"; timeout 300 node gsub/check/chromium_ab.js $p build/check/lines.json; done; echo "last done"
