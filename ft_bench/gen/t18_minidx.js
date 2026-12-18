function minidx(xs){let m=0;for(let i=1;i<xs.length;i++)if(xs[i]<xs[m])m=i;return m}
console.log(minidx([5,3,8,1]))