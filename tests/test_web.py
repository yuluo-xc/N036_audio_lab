from fastapi.testclient import TestClient
from audio_watermark.web import create_app


def test_web_sample_attack_detect_recover(tmp_path):
    client=TestClient(create_app(tmp_path/'web'))
    assert client.get('/').status_code==200
    assert client.get('/api/health').json()['backend']=='CPU'
    sample=client.post('/api/sample',json={})
    assert sample.status_code==200,sample.text
    sample=sample.json(); op={k:sample[k] for k in ('job_id','stage','filename')}
    assert sample['report']['clean_detection']['n_flagged_frames']==0
    assert client.get(sample['files']['watermarked.wav']).status_code==200
    response=client.post('/api/attack',json={**op,'spec':{'kind':'silence','ratio':.2}})
    assert response.status_code==200,response.text
    attack=response.json(); op={k:attack[k] for k in ('job_id','stage','filename')}
    detection=client.post('/api/detect',json=op)
    assert detection.status_code==200,detection.text
    assert detection.json()['report']['n_flagged_frames']>0
    recovered=client.post('/api/recover',json={**op,'force':True})
    assert recovered.status_code==200,recovered.text
    assert 'recovered.wav' in recovered.json()['files']
    assert 'waveforms.png' in recovered.json()['files']
    assert client.post('/api/detect',json={**op,'filename':'../../metadata.json'}).status_code==400
    assert client.post('/api/sample',json={},headers={'Origin':'https://evil.example'}).status_code==403
    # New job imports only the received WAV and settings: no original recording.
    incoming=client.post('/api/import',files={
        'file':('received.wav',client.get(sample['files']['watermarked.wav']).content,'audio/wav'),
        'metadata':('metadata.json',client.get(sample['files']['metadata.json']).content,'application/json')})
    assert incoming.status_code==200,incoming.text
    imported=incoming.json(); imported_op={k:imported[k] for k in ('job_id','stage','filename')}
    checked=client.post('/api/detect',json=imported_op)
    assert checked.status_code==200,checked.text
    assert checked.json()['report']['n_flagged_frames']==0
    assert not (tmp_path/'web'/imported['job_id']/'embed').exists()


def test_web_auth(tmp_path,monkeypatch):
    monkeypatch.setenv('N036_PASSWORD','test-only-password')
    client=TestClient(create_app(tmp_path/'web'))
    assert client.get('/').status_code==401
    assert client.get('/',auth=('n036','test-only-password')).status_code==200
