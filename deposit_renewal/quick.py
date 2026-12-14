"""Independent, stateless ACT/365F funding worksheet. Rates are in percentage points."""
from decimal import Decimal, localcontext
import re

from .tables import Invalid


def worksheet(values):
    limits = {"principal": 10**15, "retention": 100, "offer": 100, "funding": 100,
              "days": 3660, "target": 100, "capacity": 10**15}
    if not isinstance(values, dict) or set(values) != set(limits):
        raise Invalid("fields")
    with localcontext() as ctx:
        ctx.prec = 48
        nums = {}
        for key, text in values.items():
            if not isinstance(text, str) or not re.fullmatch(r"[0-9]{1,16}(?:\.[0-9]{1,6})?", text):
                raise Invalid(key)
            n = Decimal(text)
            if n > limits[key] or (key in ("principal", "days") and n == 0):
                raise Invalid(key)
            if key=="days" and n != n.to_integral_value():
                raise Invalid(key)
            if key in ("principal","capacity") and n != n.quantize(Decimal(".01")):
                raise Invalid(key)
            nums[key]=n
        p=nums["principal"]
        kept=p*nums["retention"]/100
        need=p-kept
        funded=min(need,nums["capacity"])
        gap=need-funded
        scale=nums["days"]/36500
        renewal=kept*nums["offer"]*scale
        replacement=funded*nums["funding"]*scale
        # Rate that meets a user-defined blended annual ceiling for a fully funded book.
        ceiling=(p*nums["target"]-kept*nums["offer"])/need if need else None
        total=renewal+replacement if not gap else None
        result=dict(retained=kept,need=need,covered=funded,gap=gap,renewal=renewal,
                    replacement=replacement,total=total,
                    blended=total/p/scale if total is not None else None,
                    ceiling=ceiling if not gap else None,
                    sensitivity=need*nums["days"]/36500 if not gap else None)
        return {k:format(v,"f") if v is not None else None for k,v in result.items()}
