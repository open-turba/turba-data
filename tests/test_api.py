import importlib.util
import pytest
import turba_data as td

ESA = 'esa_worldcereal_morocco_cereals_medium'
PARCELS = 'agricultural_parcels_morocco_medium'
ALL = 'turba_morocco_all_crops_medium'

def test_list_datasets():
    assert td.list_datasets() == [ESA, PARCELS, ALL]

def test_unknown_dataset():
    with pytest.raises(ValueError):
        td.load_dataset('unknown')

@pytest.mark.skipif(importlib.util.find_spec('pyarrow') is None, reason='pyarrow unavailable')
def test_load_datasets():
    esa, parcels, combined = [td.load_dataset(name) for name in (ESA, PARCELS, ALL)]
    assert len(esa) == 132017
    assert len(parcels) == 2970
    assert len(combined) == len(esa) + len(parcels)
    assert set(combined.source) == {'esa_worldcereal', 'morocco_agricultural_parcels_gt'}
    assert not parcels.duplicated(['site_key', 'crop_id', 'requested_target_level']).any()
