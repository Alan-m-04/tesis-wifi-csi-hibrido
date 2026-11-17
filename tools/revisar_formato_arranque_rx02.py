#!/usr/bin/env python3
"""Offline origin trace/classification candidate. Never selects physical transport."""
import argparse
from pathlib import Path
from collections import Counter
import hashlib
import json
import os
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tools')]
from presence_v4_journal import digest,write_new
from startup_format_review import CandidateFramer,OfflineCandidatePresence,REVISION
from rx02_link_diagnostic.session import audit_link
from rx02_devrep_r6_n01.session import audit_devrep as audit6
from rx02_devrep_r7_n01.session import audit_devrep as audit7
from csi_live_observer import guard

SDK_COMMIT='67c1de1eebe095d554d281952fde63c16ee2dca0'
WIFI_COMMIT='a29b11bf0fe019ca0ade5459714b0b2426dfe020'
FLASH='components/bootloader_support/bootloader_flash/src/bootloader_flash_config_esp32s3.c'
LIB='components/esp_wifi/lib/esp32s3/'
# Each tuple links one new recognition rule to an inspected SDK source/literal.
ORIGINS={
 'boot_spi_speed':(FLASH,b'Boot SPI Speed : %s'),
 'boot_spi_mode':(FLASH,b'SPI Mode       : %s'),
 'boot_flash_size':(FLASH,b'SPI Flash Size : %s'),
 'wifi_driver_task':(LIB+'libpp.a',b'wifi driver task: %x, prio:%d, stack:%d, core=%d'),
 'wifi_firmware_version':(LIB+'libnet80211.a',b'wifi firmware version: %s'),
 'wifi_certification':(LIB+'libnet80211.a',b'wifi certification version: v%d.%d'),
 'wifi_nvs':(LIB+'libnet80211.a',b'config NVS flash: %s'),
 'wifi_nano':(LIB+'libnet80211.a',b'config nano formatting: %s'),
 'wifi_dynamic_data_rx':(LIB+'libpp.a',b'Init data frame dynamic rx buffer num: %d'),
 'wifi_static_mgmt_rx':(LIB+'libpp.a',b'Init static rx mgmt buffer num: %d'),
 'wifi_short_mgmt':(LIB+'libpp.a',b'Init management short buffer num: %d'),
 'wifi_dynamic_tx':(LIB+'libpp.a',b'Init dynamic tx buffer num: %d'),
 'wifi_static_tx_fg':(LIB+'libpp.a',b'Init static tx FG buffer num: %d'),
 'wifi_static_rx_size':(LIB+'libpp.a',b'Init static rx buffer size: %d'),
 'wifi_static_rx':(LIB+'libpp.a',b'Init static rx buffer num: %d'),
 'wifi_dynamic_rx':(LIB+'libpp.a',b'Init dynamic rx buffer num: %d'),
 'wifi_sta_mode':(LIB+'libnet80211.a',b'mode : sta (%02x:%02x:%02x:%02x:%02x:%02x)'),
 'wifi_tsf':(LIB+'libnet80211.a',b'enable tsf'),
 'wifi_power_save':(LIB+'libpp.a',b'Set ps type: %d, coexist: %d\n'),
}


def git_head(root):
    marker=root/'.git'
    if marker.is_file():
        value=marker.read_text().strip()
        if not value.startswith('gitdir: '):raise ValueError('Unknown git marker')
        directory=(root/value[8:]).resolve()
    else:directory=marker
    head=(directory/'HEAD').read_text().strip()
    if not head.startswith('ref: '):return head
    ref=head[5:];path=directory/ref
    if path.is_file():return path.read_text().strip()
    for line in (directory/'packed-refs').read_text().splitlines():
        if not line.startswith(('#','^')) and line.endswith(' '+ref):return line.split()[0]
    raise ValueError('Git ref not found')


def archive_member(data,position):
    assert data.startswith(b'!<arch>\n')
    index=8;names=b''
    while index+60<=len(data):
        header=data[index:index+60];size=int(header[48:58].decode().strip());start=index+60
        name=header[:16].decode().strip()
        if name=='//':names=data[start:start+size]
        elif name.startswith('/') and name[1:].isdigit():
            n=int(name[1:]);name=names[n:names.find(b'/\n',n)].decode()
        if start<=position<start+size:return name.rstrip('/')
        index=start+size+(size%2)
    raise ValueError('Literal outside archive member')


def source_trace(sdk):
    if git_head(sdk)!=SDK_COMMIT or git_head(sdk/'components/esp_wifi/lib')!=WIFI_COMMIT:
        raise ValueError('Expected pinned IDF/WiFi commits required')
    trace={};files={}
    extras=['LICENSE','components/esp_wifi/lib/LICENSE','components/log/include/esp_log.h',
      'components/bootloader_support/src/esp32s3/bootloader_esp32s3.c',
      'components/bootloader_support/src/bootloader_init.c','components/bootloader_support/src/bootloader_utility.c',
      'components/bootloader_support/src/esp_image_format.c','components/esp_system/port/cpu_start.c',
      'components/esp_system/startup_funcs.c','components/esp_app_format/esp_app_desc.c',
      'components/efuse/src/esp_efuse_startup.c','components/heap/heap_caps_init.c',
      'components/spi_flash/esp_flash_api.c','components/esp_hw_support/sleep_gpio.c',
      'components/freertos/app_startup.c','components/esp_wifi/src/wifi_init.c','components/esp_phy/src/phy_init.c']
    for name in sorted(set(extras+[name for name,_ in ORIGINS.values()])):
        path=sdk/name
        if not path.is_file():raise ValueError('SDK source missing: '+name)
        files[str(path)]=dict(bytes=path.stat().st_size,sha256=digest(path))
    for rule,(name,literal) in ORIGINS.items():
        path=sdk/name;data=path.read_bytes()
        pos=data.find(literal+b'\0') if path.suffix=='.a' else data.find(literal)
        if pos<0:raise ValueError('Expected SDK format not found: '+rule)
        trace[rule]=dict(source=name,format_literal=literal.decode(),byte_offset=pos,
            source_sha256=files[str(path)]['sha256'],source_line=None if path.suffix=='.a' else data[:pos].count(b'\n')+1,
            archive_member=archive_member(data,pos) if path.suffix=='.a' else None,
            visibility='binary literal; C implementation unavailable' if path.suffix=='.a' else 'C source inspected')
    return dict(sdk_root=str(sdk),sdk_commit=SDK_COMMIT,wifi_lib_commit=WIFI_COMMIT,
        licenses={'SDK':'Apache-2.0; LICENSE','wifi_lib':'Apache-2.0; components/esp_wifi/lib/LICENSE'},
        formats=trace,files=files)


def preamble_origin(number,kind):
    # These are provenance groups, not new exemptions. ROM code is not inspected.
    if number==1:return dict(classification='corrupt_unframed_fragment',origin='unknown physical cause',
        explanation='Not a complete CSI_DATA row; non-UTF8 0xfd and embedded ROM text. Firmware decimal printf cannot encode int8 as a raw 0xfd.')
    if 2<=number<=10:return dict(classification='observed_ROM_startup_text',origin='ESP32-S3 ROM; implementation not inspected')
    groups=[(11,15,'components/bootloader_support/src/bootloader_init.c'),
      (16,18,FLASH),(19,19,'components/bootloader_support/src/bootloader_init.c'),
      (20,25,'components/bootloader_support/src/bootloader_utility.c'),
      (26,31,'components/bootloader_support/src/esp_image_format.c'),
      (32,33,'components/bootloader_support/src/bootloader_utility.c'),
      (34,34,'components/esp_system/port/cpu_start.c'),(35,36,'components/esp_system/startup_funcs.c'),
      (37,42,'components/esp_app_format/esp_app_desc.c'),(43,45,'components/efuse/src/esp_efuse_startup.c'),
      (46,50,'components/heap/heap_caps_init.c'),(51,52,'components/spi_flash/esp_flash_api.c'),
      (53,54,'components/esp_hw_support/sleep_gpio.c'),(55,56,'components/freertos/app_startup.c'),
      (57,58,'WiFi/PP ROM version strings; binary library provenance, not inspected ROM C'),
      (59,71,'components/esp_wifi/lib/esp32s3; exact literal mapped separately'),
      (72,81,'components/esp_wifi/src/wifi_init.c'),(82,82,'components/esp_phy/src/phy_init.c'),
      (83,85,'components/esp_wifi/lib/esp32s3; exact literal mapped separately'),
      (87,87,'ESP-NOW init; emitted on esp_now_init in firmware/csi_recv_02/main/app_main.c'),
      (90,90,'firmware/csi_recv_02/main/app_main.c:288')]
    origin=next((name for lo,hi,name in groups if lo<=number<=hi),'original startup classification')
    return dict(classification='expected_startup_text_still_in_strict_preamble',origin=origin,
                evidence_limit='Component/format origin; not attestation of full installed firmware')


def inspect_bundle(root,auditor,trace):
    native=auditor(root);raw=(root/'rx-02.serial.log').read_bytes()
    ops=[json.loads(line) for line in (root/'operations.jsonl').read_text().splitlines()]
    events=json.loads((root/'events.json').read_text());original=[e for e in events if e['kind']=='line']
    candidate=CandidateFramer('RX-02');revised=[];offset=0;index=0
    for op in ops:
        if op['op']!='chunk':continue
        data=op['data'];assert data['offset']==offset
        chunk=raw[offset:offset+data['size']];assert hashlib.sha256(chunk).hexdigest()==data['sha256']
        revised.extend(candidate.feed(chunk,index,dict(started_ns=str(data['started_ns']),returned_ns=str(data['returned_ns']))))
        offset+=len(chunk);index+=1
    assert offset==len(raw) and len(original)==len(revised) and candidate.length==0
    changed=[]
    for old,new in zip(original,revised):
        before=old['evidence']
        assert all(new[k]==before[k] for k in ('line_1based','line_sha256','byte_offset','byte_end',
            'first_read_index','last_read_index','first_read_started_ns','returned_ns'))
        if before['kind']!=new['kind']:
            rule=new['candidate_format_id'];assert before['kind']=='invalid' and before['reason']=='unrecognized_bytes'
            changed.append(dict(line_1based=before['line_1based'],native_kind=before['kind'],native_reason=before['reason'],
                candidate_kind=new['kind'],rule=rule,origin=trace['formats'][rule],line_sha256=new['line_sha256']))
    assert len(changed)==19
    assert revised[0]['kind']=='invalid' and revised[0]['reason']=='invalid_utf8'
    ready=next(e['evidence']['line_1based'] for e in original if e['evidence']['kind']=='ready')
    assert all(x['line_1based']<ready for x in changed)
    return native,dict(bundle=str(root.relative_to(ROOT)),classification_candidate=REVISION,derived_offline_only=True,
       native_invalid_lines=[e['evidence']['line_1based'] for e in original if e['evidence']['kind']=='invalid'],
       candidate_invalid_lines=[l['line_1based'] for l in revised if l['kind']=='invalid'],changed=changed,
       original_raw_sha256=hashlib.sha256(raw).hexdigest(),raw_bytes_unchanged=True,
       post_READY_changed_lines=[],candidate_tail_bytes=candidate.length,
       preamble_origins=[dict(line_1based=a['line']['line_1based'],line_sha256=a['line']['line_sha256'],
           **preamble_origin(a['line']['line_1based'],a['line']['kind'])) for a in native['state']['exploration']['anomalies']])


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-new',type=Path,required=True);p.add_argument('--sdk-root',type=Path)
    args=p.parse_args(argv);out=args.output_new.resolve()
    if not out.is_relative_to((ROOT/'results/local').resolve()):raise ValueError('New output must be inside results/local')
    sdk=args.sdk_root
    if sdk is None:sdk=Path(json.loads((ROOT/'build/RX-02/project_description.json').read_text())['idf_path'])
    sdk=sdk.resolve();trace=source_trace(sdk)
    out.mkdir(parents=True,exist_ok=False)
    protected=dict(trace['files'])
    def protect(path):protected[str(path)]=dict(bytes=path.stat().st_size,sha256=digest(path))
    for folder in ('results/local/diagnostico-enlace-rx02-r1','results/local/preparacion-diagnostico-enlace-rx02-r1',
                   'results/local/devrep-rx02-r6-N01','results/local/devrep-rx02-r7-N01',
                   'results/local/auditoria-calidad-enlace-rx02-r1'):
        for path in (ROOT/folder).rglob('*'):
            if path.is_file():protect(path)
    for name in ('results/AUDITORIA_CALIDAD_ENLACE_RX02_R1.md','src/availability_window.py',
                 'src/persistent_presence_v4.py','src/presence_v4_exploratory.py','firmware/csi_recv_02/main/app_main.c',
                 'build/RX-02/project_description.json','build/RX-02/csi_recv_02.elf'):
        protect(ROOT/name)
    for folder in ('diagnostico-enlace-rx02-r1','devrep-rx02-r6-N01','devrep-rx02-r7-N01'):
        provenance=json.loads((ROOT/'results/local'/folder/'provenance.json').read_text())
        for entry in provenance['sources']:
            path=ROOT/entry['path'];assert digest(path)==entry['sha256'];protect(path)
    write_new(out/'originales-antes.json',protected);write_new(out/'origen-sdk.json',trace)
    audits={};comparisons={}
    for folder,auditor in (('diagnostico-enlace-rx02-r1',audit_link),('devrep-rx02-r6-N01',audit6),('devrep-rx02-r7-N01',audit7)):
        native,comparison=inspect_bundle(ROOT/'results/local'/folder,auditor,trace)
        audits[folder]=native;comparisons[folder]=comparison
        write_new(out/(folder+'.native.json'),native)
    write_new(out/'comparacion-clasificador.json',comparisons)
    # A separate derived replay shows that the one genuinely corrupt line still rejects the connection.
    bundle=ROOT/'results/local/diagnostico-enlace-rx02-r1';raw=(bundle/'rx-02.serial.log').read_bytes()
    model=OfflineCandidatePresence(json.loads((bundle/'plan.json').read_text()),evidence_type='physical_capture')
    for line in (bundle/'operations.jsonl').read_text().splitlines():
        op=json.loads(line);data=dict(op['data'])
        if op['op']=='chunk':
            offset=data.pop('offset');size=data.pop('size');data.pop('sha256');data['chunk']=raw[offset:offset+size]
        model.apply(op['op'],op['now_ns'],**data)
    candidate_state=model.summary();native=audits['diagnostico-enlace-rx02-r1']['state']
    assert Counter(candidate_state['connection']['reasons'])=={'format:RX-02':1,'preamble_anomaly:RX-02':1}
    assert candidate_state['fatal']==native['fatal'] and candidate_state['initial_available_ns']==native['initial_available_ns']
    assert candidate_state['closed']==native['closed'] and candidate_state['connection']['quality_ok'] is False
    write_new(out/'replay-candidato-no-nativo.json',dict(candidate_state=candidate_state,
       native_result_replaced=False,physical_capture_executed=False,eligible_for_capture=False))
    for path,expected in protected.items():
        q=Path(path);assert q.stat().st_size==expected['bytes'] and digest(q)==expected['sha256'],path
    assert audit_link(bundle)==audits['diagnostico-enlace-rx02-r1']
    assert audit6(ROOT/'results/local/devrep-rx02-r6-N01')==audits['devrep-rx02-r6-N01']
    assert audit7(ROOT/'results/local/devrep-rx02-r7-N01')==audits['devrep-rx02-r7-N01']
    write_new(out/'verificacion-final.json',dict(protected_files_unchanged=len(protected),historical_results_unchanged=True,
        native_audits_identical=True,physical_UART_opened=False,physical_capture_executed=False,flashing_executed=False,
        candidate_revision=REVISION,changed_startup_lines_per_bundle=19,remaining_invalid_line_per_bundle=1))
    print(json.dumps(dict(output=str(out.relative_to(ROOT)),historical_results_unchanged=True,
        changed_startup_lines_per_bundle=19,remaining_invalid_line_per_bundle=1,physical_UART_opened=False),indent=2))
    return 0


if __name__=='__main__':
    sys.addaudithook(guard)
    def no_hardware(event,args):
        if event=='subprocess.Popen':raise AssertionError('No subprocesses during offline review')
        if event=='open' and isinstance(args[0],(str,bytes)) and os.fsdecode(args[0]).startswith('/dev/'):
            raise AssertionError('No devices during offline review')
    sys.addaudithook(no_hardware)
    raise SystemExit(main())
