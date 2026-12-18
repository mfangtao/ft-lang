f sum(xs){t=0 for x in xs{t=t+x} t}

f map_add(xs,k){out=[] for x in xs{push(out,x+k)} out}

f main(){xs=[1,2,3,4,5] print(sum(xs)) print(map_add(xs,10)) print(sum(map_add(xs,10)))}
