f word_count(s){d={} for w in split(s," "){if w!=""{d[w]=get(d,w,0)+1}} d}

f top1(d){best="" n=0 for k in keys(d){v=get(d,k) if v>n{best=k n=v}} best}

f main(){d=word_count("a b a c a b") print(d) print(top1(d))}
