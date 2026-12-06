from pathlib import Path
import pytest
from audio_watermark.pipeline import synthetic
from audio_watermark.datasets import prepare_dataset
from audio_watermark.experiments import run_experiments
from audio_watermark.io import save_json,load_json


def test_dataset_experiment_resume_and_split_guard(tmp_path):
    raw=tmp_path/'raw'; raw.mkdir()
    for seed in range(2): synthetic(raw/f'source{seed}.wav',duration=1.2,seed=seed)
    data=tmp_path/'prepared'
    prep=prepare_dataset(raw,data,seconds=.5,limit=4,split='test')
    assert prep['segments']==4
    manifest=load_json(data/'manifest.json')
    assert len({r['source_group'] for r in manifest['rows']})==2
    suite=tmp_path/'suite.json'
    save_json(suite,{'variants':[{'name':'quick','preset':'paper_faithful'}], 'attacks':[{'kind':'none'},{'kind':'random_frames','ratio':.2}]})
    result=run_experiments([data/'manifest.json'],suite,tmp_path/'run',limit=1,progress=lambda _:None)
    assert result['counts']=={'ok':2}
    again=run_experiments([data/'manifest.json'],suite,tmp_path/'run',limit=1,resume=True,progress=lambda _:None)
    assert result==again
    assert (tmp_path/'run'/'metrics.csv').exists()
    save_json(suite,{'purpose':'tuning'})
    with pytest.raises(ValueError,match='dev'):
        run_experiments([data/'manifest.json'],suite,tmp_path/'other',split='test')


def test_invalid_capacity_is_counted(tmp_path):
    raw=tmp_path/'raw';raw.mkdir();synthetic(raw/'x.wav',duration=1)
    prepare_dataset(raw,tmp_path/'data',seconds=.5,limit=1,split='test')
    suite=tmp_path/'suite.json';save_json(suite,{'variants':[{'name':'bad','overrides':{'refs_per_group':440}}]})
    result=run_experiments([tmp_path/'data'/'manifest.json'],suite,tmp_path/'run',progress=lambda _:None)
    assert result['counts']=={'invalid_config':1}
