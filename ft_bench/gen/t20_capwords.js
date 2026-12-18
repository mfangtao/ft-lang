function cap(w){return w[0].toUpperCase()+w.slice(1)}
function caps(s){return s.split(" ").map(cap).join(" ")}
console.log(caps("hello world foo"))