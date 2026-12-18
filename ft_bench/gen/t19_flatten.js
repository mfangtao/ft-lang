function fl(xs){const out=[];for(const x of xs){if(Array.isArray(x))out.push(...fl(x));else out.push(x)}return out}
console.log(fl([[1,[2]],3]))