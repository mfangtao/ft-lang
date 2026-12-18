function prime(n){if(n<2)return false;for(let i=2;i*i<=n;i++)if(n%i===0)return false;return true}
const out=[];
for(let n=1;n<=10;n++)if(prime(n))out.push(n);
console.log(out)