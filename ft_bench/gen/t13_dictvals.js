function dsum(d){let t=0;for(const k in d)t+=d[k];return t}
console.log(dsum({"a":1,"b":2,"c":3}))