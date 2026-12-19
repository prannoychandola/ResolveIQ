"""Seeded fictional business reviews; no claim of real operational data."""
from datetime import date,timedelta
import random
def demo():
    rng=random.Random(42); rows=[]
    complaints={
      'delivery':['The delivery was late and the courier was terrible.','My parcel arrived two days late.','Shipping was awful; the package never arrived.','The delivery was unacceptable.'],
      'service':['The staff were rude and unhelpful.','Customer support was terrible.','The service was disappointing and slow.'],
      'quality':['The product was broken.','Terrible quality, arrived damaged.','The food tasted stale and awful.'],
      'pricing':['The price was outrageous.','The refund process was terrible.','I was charged twice.'],
      'availability':['The item was out of stock, very disappointing.','Nothing was available.']}
    praise=['Helpful staff and great quality.','Wonderful service and friendly staff.','Fresh food and fair price.','The product arrived quickly and I love it.','Excellent experience.']
    for day in range(90):
        for j in range(18):
            own=j<15; branch=['North','Central','South'][j%3] if own else 'Oak & Co. (competitor)'
            change=(day>=60 and branch=='North')
            p=.55 if change else (.16 if own else .10)
            bad=rng.random()<p
            if bad:
                a=rng.choices(list(complaints),weights=[12,2,2,1,1] if change else [2,3,3,2,1])[0]
                text=rng.choice(complaints[a]); rating=rng.choice([1,2])
                if rng.random()<.15:text='The staff were wonderful, but '+text.lower()
            else:text=rng.choice(praise);rating=rng.choice([4,5])
            rows.append(dict(id=f'R{day:02}-{j:02}',date=str(date(2026,8,1)+timedelta(days=day)),branch=branch,rating=rating,text=text,source='owned' if own else 'competitor'))
    return rows
