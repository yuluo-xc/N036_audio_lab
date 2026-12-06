from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest
from audio_watermark.config import Config
from audio_watermark.cs import omp
from audio_watermark.embed import embed_signal
from audio_watermark.detect import detect_signal
from audio_watermark.recover import detect_and_recover
from audio_watermark.framing import pad_signal, split_groups, merge_groups, chronological_flags
from audio_watermark.io import read_audio, write_audio, load_json, save_json
from audio_watermark.pipeline import preset, embed_file, receive_file, attack_file, run_case, synthetic
from audio_watermark.metrics import confusion
from audio_watermark.attacks import apply_attack, AttackUnavailable


@pytest.mark.parametrize('patch',[{'refs_per_group':440},{'alpha':float('nan')},{'frame_len_override':882}, {'seed':-1}, {'dct_keep_ratio':2},{'omp_sparsity':0},{'bits_per_ref':2}, {'grouping':'invalid'}])
def test_rejects_invalid_config(patch):
    with pytest.raises(ValueError): replace(preset(),**patch)


def test_config_roundtrip():
    cfg=preset(); assert Config.from_dict(json.loads(json.dumps(cfg.to_dict()))).fingerprint()==cfg.fingerprint()
    with pytest.raises(ValueError): Config.from_dict({'typo':1})


@pytest.mark.parametrize('name',['paper_faithful','best_recovery','best_balanced'])
def test_presets_valid(name): assert preset(name).frame_len>0


@pytest.mark.parametrize('grouping',['contiguous','permuted'])
def test_time_mapping(cfg,signal,grouping):
    cfg=replace(cfg,grouping=grouping)
    padded,_,_=pad_signal(signal[:-13],cfg)
    assert np.array_equal(merge_groups(split_groups(padded,cfg),cfg),padded)
    y,_=embed_signal(signal[:-13],cfg)
    assert not chronological_flags(detect_signal(y,cfg)[0],cfg).any()
    y[cfg.frame_len:2*cfg.frame_len]=0
    assert np.flatnonzero(chronological_flags(detect_signal(y,cfg)[0],cfg)).tolist()==[1]


@pytest.mark.parametrize('subtype',['FLOAT','PCM_16','PCM_24'])
def test_file_roundtrip_new_process(tmp_path,subtype):
    source=tmp_path/'输入 声音.wav'; synthetic(source,duration=.6)
    target=tmp_path/'embedded'; cfg=preset()
    report=embed_file(source,target,cfg,subtype)
    assert report['clean_detection']['n_flagged_frames']==0
    # Separate process cannot access in-memory reference values.
    command=[sys.executable,'-m','audio_watermark','detect','--input',str(target/'watermarked.wav'),
             '--metadata',str(target/'metadata.json'),'--out',str(tmp_path/'decoded')]
    completed=subprocess.run(command,capture_output=True,text=True,timeout=60)
    assert completed.returncode==0,completed.stderr
    assert load_json(tmp_path/'decoded'/'report.json')['n_flagged_frames']==0
    packet=load_json(target/'metadata.json')
    assert not {'reference_levels','original','v','measurements'} & packet.keys()


def test_silence_short_and_all_damaged(tmp_path):
    cfg=preset(); path=tmp_path/'silence.wav'; write_audio(path,np.zeros(1000),cfg.sr)
    embed_file(path,tmp_path/'e',cfg)
    y,sr,_=read_audio(tmp_path/'e'/'watermarked.wav',target_sr=cfg.sr)
    assert not chronological_flags(detect_signal(y,cfg)[0],cfg).any()
    restored,_,statuses=detect_and_recover(np.zeros_like(y),cfg,force=True)
    assert all(not s['recovered'] for s in statuses)
    assert np.isfinite(restored).all()
    with pytest.raises(ValueError): embed_signal(np.array([]),cfg)
    with pytest.raises(ValueError): embed_signal(np.array([np.nan]),cfg)


def test_wrong_length_is_not_repaired_using_original(tmp_path):
    source=tmp_path/'x.wav'; synthetic(source,duration=.6)
    embed_file(source,tmp_path/'e')
    attack_file(tmp_path/'e'/'watermarked.wav',tmp_path/'e'/'metadata.json',tmp_path/'a',{'kind':'delete','ratio':.1})
    report=receive_file(tmp_path/'a'/'attacked.wav',tmp_path/'e'/'metadata.json',tmp_path/'r',recover=True)
    assert report['status']=='unsupported_alignment'
    assert not (tmp_path/'r'/'recovered.wav').exists()


def test_pcm_clipping_and_stereo_rejection(tmp_path):
    import soundfile as sf
    with pytest.raises(ValueError): write_audio(tmp_path/'clip.wav',np.array([1.2,-1.2]),16000,'PCM_16')
    sf.write(tmp_path/'stereo.wav',np.zeros((1000,2)),16000)
    with pytest.raises(ValueError): read_audio(tmp_path/'stereo.wav')
    x,_,_=read_audio(tmp_path/'stereo.wav',prepare=True); assert x.ndim==1


def test_confusion_denominators():
    result=confusion([1,1,0,0],[1,0,1,0])
    assert result['recall']==.5 and result['fpr']==.5 and result['tp']==1
    assert confusion([0,0],[0,0])['recall'] is None


def test_omp_zero_and_column_scaling():
    rng=np.random.default_rng(15); a=rng.normal(size=(60,100)); a*=np.geomspace(.01,100,100)
    x=np.zeros(100); x[[1,24,73]]=[1,.3,-.5]
    assert np.allclose(omp(a,a@x,3),x,atol=1e-7)
    assert np.count_nonzero(omp(a,np.zeros(60)))==0


def test_attack_truth_and_codec_skip(monkeypatch):
    cfg=preset(); x=np.ones(cfg.frame_len*cfg.frames_per_group)*.1
    result=apply_attack(x,cfg,{'kind':'silence','ratio':.2,'seed':9})
    assert result.sample_mask.sum()==round(.2*len(x))
    assert np.array_equal(result.signal[result.sample_mask],np.zeros(result.sample_mask.sum()))
    assert not apply_attack(x,cfg,{'kind':'gain'}).sample_mask.any()
    monkeypatch.setattr('audio_watermark.attacks.shutil.which',lambda _:None)
    with pytest.raises(AttackUnavailable): apply_attack(x,cfg,{'kind':'mp3'})


def test_full_case_generates_measured_results(tmp_path):
    synthetic(tmp_path/'sample.wav',duration=.8)
    result=run_case(tmp_path/'sample.wav',tmp_path/'case',preset(),{'kind':'random_frames','ratio':.2},force=True,plots=True)
    assert result['status']=='ok'
    assert 'region_gain_db' in result['metrics']
    assert result['metrics']['tp']>0
    assert (tmp_path/'case'/'waveforms.png').exists()
    assert (tmp_path/'case'/'waveforms.csv').exists()


def test_best_recovery_preset_improves_20pct_tamper(tmp_path):
    synthetic(tmp_path/'sample.wav',duration=1.2)
    base=run_case(tmp_path/'sample.wav',tmp_path/'base',preset('paper_faithful'),{'kind':'silence','ratio':.2,'seed':31},force=True)
    best=run_case(tmp_path/'sample.wav',tmp_path/'best',preset('best_recovery'),{'kind':'silence','ratio':.2,'seed':31},force=False)
    assert best['status']=='ok'
    assert best['metrics']['recall']==1.0
    assert best['metrics']['fpr']==0.0
    assert best['metrics']['region_gain_db'] > base['metrics']['region_gain_db'] + 3.0
    assert best['metrics']['region_gain_db'] > 8.0


def test_resample_updown_direction():
    cfg=preset('paper_faithful')
    x=np.sin(2*np.pi*440*np.arange(cfg.frame_len*cfg.frames_per_group)/cfg.sr)*0.2
    up=apply_attack(x,cfg,{'kind':'resample_updown'})
    down=apply_attack(x,cfg,{'kind':'resample','target_sr':8000})
    assert up.aligned and up.details['resample_direction']=='up_then_down'
    assert down.aligned and down.details['resample_direction']=='down_then_up'
