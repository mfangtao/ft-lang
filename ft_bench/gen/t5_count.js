function count(s){const d={};for(const w of s.split(" ")){if(w!=="")d[w]=(d[w]||0)+1}return d}
console.log(count("a b a c a b"))
