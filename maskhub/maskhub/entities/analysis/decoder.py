import pandas as pd
import simplejson


class NaNEncoder(simplejson.JSONEncoder):
    def default(self, obj):
        if pd.isna(obj):
            return None
        return super().default(obj)
