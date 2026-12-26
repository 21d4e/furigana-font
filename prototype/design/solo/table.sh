# usage: table.sh name   (net.pt, contexts.npz made once; ROW PRICE RARE MAXS PRIOR DOUBT from the environment)
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; O=$S/solo; N=$S/nn/bin/python; A=$O/a.npz; B=$O/b.npz; D=$O/dev.npz; n=$1; export PROCS=${PROCS:-3}
[ -s $O/contexts.npz ] || $N gsub/corrections/contexts.py build/net/numbering.npz $O/net.pt $O/contexts.npz seen=$A:tatoeba seen=$A:wikipedia seen=$A:cc seen=$A:novels seen=$B:newcc seen=$B:newwiki seen=$B:words seen=$B:names seen=$B:real seen=$B:han
$N $O/table.py build/net/numbering.npz $O/net.pt $O/contexts.npz $O/$n.pkl &&
$N $O/answers.py count $O/$n.pkl $O/$n.counts.npz cc=$A:cc wiki=$A:wikipedia novels=$A:novels tatoeba=$A:tatoeba words=$B:words names=$B:names real=$B:real han=$B:han newcc=$B:newcc newwiki=$B:newwiki | tail -1 &&
$N $O/answers.py write $O/$n.pkl $O/$n.counts.npz $O/$n.json running=$B:newcc cc=$D:cc wiki=$D:wiki tatoeba=$D:tatoeba words=$D:wordsdev
echo "exit $?"
