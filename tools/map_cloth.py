"""Bake the photographed cloth's warp and weft coordinates. Run with Pillow, numpy and scipy."""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.interpolate import PchipInterpolator


STATIC = Path(__file__).resolve().parents[1] / "static"


def curve(axis, knots):
    a, b = np.transpose(knots)
    return PchipInterpolator(a, b)(np.clip(axis, a[0], a[-1]))


def bake(product, width, height):
    photo = Image.open(STATIC / ("hooded-dress.webp" if product == "dress" else f"{product}-sample.webp"))
    w, h = photo.size
    yy, xx = np.indices((h, w))
    x, y = (xx + .5) * width / w, (yy + .5) * height / h
    rgb = np.asarray(photo).astype(float)
    # Red and green hold transverse and longitudinal yarn coordinates. Blue selects
    # the exposed surface. Alpha softens the transition at the photographed seam.
    result = np.zeros((h, w, 4), dtype=np.uint8)

    def put(u, v, kind, opacity):
        alpha = np.clip(opacity, 0, 1)
        mask = alpha > 0
        for i, val in enumerate([np.clip(u, 0, 1)*255, np.floor(np.mod(v, 1)*256), kind + np.floor(np.mod(v*256, 1)*8), alpha*255]):
            result[:, :, i][mask] = np.broadcast_to(val, x.shape)[mask].round().astype('uint8')

    if product == 'pillow':
        left = curve(y, [(28,30),(38,26),(85,36),(145,43),(168,42),(222,35),(250,22),(264,23)])
        right = curve(y, [(28,276),(38,282),(91,268),(132,261),(147,258),(164,262),(221,267),(251,283),(264,283)])
        u = (x-left)/(right-left)
        top = curve(x, [(22,38),(34,28),(91,42),(146,49),(157,58),(174,48),(224,38),(272,27),(284,38)])
        bottom = curve(x, [(21,262),(29,266),(98,259),(156,256),(212,259),(272,266),(284,262)])
        depth = (y-top)/(bottom-top)
        # The stuffed face rounds away toward the piping on all four sides.
        warp = u + .031*np.sin(2*np.pi*u)*np.sin(np.pi*depth) + .008*np.sin(y/16)*(2*u-1)**4
        v = depth + .028*np.sin(2*np.pi*depth)*np.sin(np.pi*u)
        edge = np.minimum.reduce([x-left,right-x,y-top,bottom-y])
        put(warp,v,100,np.clip(edge+1,0,1)*np.clip((244-rgb[:,:,2])/18,0,1))
    elif product == 'bookmark':
        left = 72 + .6*np.sin(y/45)
        right = 141 + .4*np.cos(y/42)
        put((x-left)/(right-left),(y-54)/277,100,
            np.minimum.reduce([x-left,right-x,y-53,332-y])+1)
    elif product == 'scarf':
        # The back tail, loop and near tail overlap in that order.
        blue = rgb[:,:,2]
        silhouette = np.clip((233-blue)/24,0,1)
        for row in range(h):
            hits = np.flatnonzero((blue[row] < 215))
            if len(hits) and 16 < y[row,0] < 430:
                silhouette[row,hits[0]+2:hits[-1]-1] = 1
        seam = curve(y,[(28,151),(54,142),(90,125),(140,110),(215,96),(300,89),(370,85),(426,84)])
        left = curve(y,[(20,96),(38,68),(62,52),(90,43),(125,35),(180,29),(248,23),(314,18),(371,14)])
        right = curve(y,[(20,129),(33,160),(57,174),(89,185),(140,191),(182,191),(240,195),(314,201),(424,207)])
        put((x-left)/np.maximum(right-left,1),(y-20)/397,60,silhouette*(y>17)*(y<321))
        u = (x-left)/(seam-left+1)
        back_end = 314+9*np.clip(u,0,1)
        put(u,(y-28)/296,60,silhouette*np.clip(back_end-y+1,0,1)*(x<seam+2))
        # Oblique knitted rows fan around the rolled neck.
        low = curve(x,[(40,91),(52,114),(75,134),(105,141),(123,128),(152,66),(166,43)])
        high = curve(x,[(40,85),(55,55),(78,30),(99,20),(122,17),(149,25),(166,43)])
        cross = (y-high)/np.maximum(low-high,1)
        put(cross,(x-40)/160,80,silhouette*(y<low)*(x<166)*(y>=high-3))
        u = (x-seam)/np.maximum(right-seam,1)
        # Smooth narrowing of the near tail as it turns back over the shoulder.
        cap = curve(x,[(108,150),(120,99),(131,69),(145,42),(154,34),(162,37),(178,62),(192,135)])
        end = 426+3*np.sin(np.pi*u)-6*u
        fold = u+.038*np.sin(2*np.pi*u)*np.clip((330-y)/265,0,1)
        put(fold,(y-31+5*np.sin(2*np.pi*u))/397,100,
            silhouette*(x>=seam)*(y>=cap)*np.clip(end-y+1,0,1))
    else:
        alpha = rgb[:,:,3]/255
        # Sweep one continuous ribbon down each front edge, with its outer and
        # inner edges measured independently at the hood, chest and curved hem.
        for side in [-1,1]:
            height_line = np.array([3,7,15,26,38,48,54,58,63,71,100,220,360,448])
            outer = [1,12,20,26,33,39,40,37,20,10,9,9,10,11]
            inner = [0,5,13,20,27,32,32,22,10,2,2,2,2,2]
            a = curve(y,list(zip(height_line,inner)))
            b = curve(y,list(zip(height_line,outer)))
            dist = (x-138.5)*side
            u = (dist-a)/np.maximum(.6,b-a)
            put(u,(y+3)/451,100,alpha*np.clip(np.minimum(dist-a,b-dist)+.6,0,1)*(y>=3))
        for side in [-1,1]:
            # Sleeve hems slope upward toward the outside wrist.
            wrist = (x-137.5)*side
            along = (wrist-73)/36
            hem = 222-16*along
            cross = (hem-y)/10
            edge = np.minimum.reduce([along*36,(1-along)*36,hem-y,10-hem+y])
            put(cross,along*.11,60,alpha*np.clip(edge+1,0,1))
    Image.fromarray(result).save(STATIC / f"{product}-warp.png",optimize=True)


if __name__ == '__main__':
    for args in [('scarf',225,512),('pillow',306,299),('bookmark',208,430),('dress',277,450)]:
        bake(*args)
