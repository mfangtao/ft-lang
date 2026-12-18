function fb(n){return n%15==0?"fizzbuzz":n%3==0?"fizz":n%5==0?"buzz":String(n)}
for(let i=0;i<5;i++)console.log(fb(i+1))
