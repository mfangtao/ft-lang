def sort3(a,b,c):
    x,y,z = a,b,c
    if x>y: x,y = y,x
    if y>z: y,z = z,y
    if x>y: x,y = y,x
    return [x,y,z]
print(sort3(3,1,2))