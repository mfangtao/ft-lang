function process(xs){const out=[];for(const x of xs)if(x>0)out.push(x*x);return out}
console.log(process([-2,-1,0,1,2,3]))
