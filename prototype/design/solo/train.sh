S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; O=$S/solo; A=$O/a.npz; B=$O/b.npz; D=$O/dev.npz
until [ -s build/net/net.pt ]; do sleep 5; done
START=build/net/net.pt LR=0.005 THREADS=4 $S/nn/bin/python -u gsub/corrections/network.py build/net/numbering.npz $O/net.pt 8 tatoeba=$A:tatoeba:400000 wiki=$A:wikipedia:700000 cc=$A:cc:600000 novels=$A:novels:400000 \
  newcc=$B:newcc:400000 newwiki=$B:newwiki:300000 words=$B:words:400000 names=$B:names:200000:0 real=$B:real:300000:0 han=$B:han:150000:0 -- cc=$D:cc wiki=$D:wiki tatoeba=$D:tatoeba words=$D:wordsdev
echo "exit $?"
