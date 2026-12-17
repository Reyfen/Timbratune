"""Ask whether two bursts contain sufficiently comparable sounds at all."""
import numpy as np
from scipy.spatial.distance import cdist
from vowels import P

MID=P[2:-1]
REMOVE=np.eye(len(MID))-MID@np.linalg.pinv(MID)


def mismatch(a,b):
    # Relative energy distance. If the two clouds coincide, this is zero.
    # A large ratio means nearest-neighbour matching is forced across a gap.
    def distance(x,y):
        cross=cdist(x,y).mean()
        if cross<1.e-9:
            return 0.
        return max(0.,1-(cdist(x,x).mean()+cdist(y,y).mean())/(2*cross))
    x,y=a[:,2:-1]@REMOVE,b[:,2:-1]@REMOVE
    absolute=np.linalg.norm(np.median(x,axis=0)-np.median(y,axis=0))
    return distance(a,b),distance(x,y),absolute


# Fixed using the jump development speakers and eight Japanese speakers.
RELATIVE_LIMIT=0.405
ABSOLUTE_LIMIT=14.4735


def comparable(relative,absolute):
    return (relative<=RELATIVE_LIMIT)|(absolute<=ABSOLUTE_LIMIT)
