class Pt:
    def __init__(self,x,y):
        self.x=x
        self.y=y
def dist2(a,b):
    dx=a.x-b.x
    dy=a.y-b.y
    return dx*dx+dy*dy
print(dist2(Pt(0,0),Pt(3,4)))
