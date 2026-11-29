# SAKSHI head-detector fine-tune (RF-DETR Nano on SCUT-HEAD) for a Kaggle T4 kernel (internet + GPU on).
# Port of models/finetune_heads_colab.ipynb; changes: 640 px (was 512), up to 80 epochs with early stopping (was 30 fixed), threshold picked on the Part A (classroom)
# images of valid only, data in /tmp, outputs in /kaggle/working/out (attach that kernel as input to scripts/gpu_runs.sh).
# v3 (2026-11-29): the checkpoint is chosen by *count MAE* on Part A valid (counting is the task; mAP75 is 0.28 and the
# mAP-based early stop ended at epoch 45), then a short Part A-only second stage (classroom CCTV is the deployment
# domain) is kept only if it lowers that valid MAE. Test images are never used for any choice.
import os, sys, glob, json, shutil, random, subprocess, xml.etree.ElementTree as ET
from pathlib import Path

def sh(c, check=True):
    print("$", c, flush=True)
    r = subprocess.run(c, shell=True)
    if check and r.returncode:
        raise SystemExit(f"FAILED ({r.returncode}): {c}")

# Data + checkpoints in /tmp (not saved); only /kaggle/working/out is kept as kernel output.
W = Path('/tmp/work'); SCUT = W / 'scut'; OUT = Path('/kaggle/working/out'); TRAIN = W / 'train_heads'
W.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
sh("nvidia-smi -L")
sh('pip install -q "rfdetr[train,onnx]==1.11.2" gdown==5.2.0 patool==4.0.1')
sh("apt-get -qq install -y unrar >/dev/null 2>&1 || true", check=False)

# 1. SCUT-HEAD (research use only; never redistributed).
SCUT.mkdir(exist_ok=True)
for name, fid in [('PartA', '1yaOF9os5wPVNNG4GVzNyULLVe74vdrBE'), ('PartB', '1LZ_KlTPStDEcqycfqUkDkqQ-aNMMC3cl')]:
    if not glob.glob(str(SCUT / f'*{name}*')):
        sh(f"gdown --fuzzy 'https://drive.google.com/open?id={fid}' -O '{SCUT / (name + '.archive')}'")
import patoolib
for f in list(SCUT.glob('*.archive')):
    patoolib.extract_archive(str(f), outdir=str(SCUT / f.stem), verbosity=-1)
sh(f"find {SCUT} -maxdepth 3 -type d | head -30")

# 2. Pascal VOC -> COCO in RF-DETR's folder layout (train/ valid/ test/).
def voc_root(part):
    for p in (SCUT / part).rglob('JPEGImages'):
        return p.parent
    raise FileNotFoundError(part)

def ids(root, split):
    f = root / 'ImageSets' / 'Main' / f'{split}.txt'
    return [l.strip() for l in f.read_text().split() if l.strip()]

def to_coco(items, out_dir):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    images, anns, aid = [], [], 1
    for iid, (root, stem) in enumerate(items, 1):
        x = ET.parse(root / 'Annotations' / f'{stem}.xml').getroot()
        w, h = int(x.find('size/width').text), int(x.find('size/height').text)
        fname = f'{root.parent.name}_{stem}.jpg'
        shutil.copy(root / 'JPEGImages' / f'{stem}.jpg', out / fname)
        images.append({'id': iid, 'file_name': fname, 'width': w, 'height': h})
        for o in x.findall('object'):
            b = o.find('bndbox')
            x1, y1, x2, y2 = (float(b.find(k).text) for k in ('xmin', 'ymin', 'xmax', 'ymax'))
            if x2 <= x1 or y2 <= y1:
                continue
            anns.append({'id': aid, 'image_id': iid, 'category_id': 1, 'bbox': [x1, y1, x2 - x1, y2 - y1],
                         'area': (x2 - x1) * (y2 - y1), 'iscrowd': 0}); aid += 1
    json.dump({'images': images, 'annotations': anns, 'categories': [{'id': 1, 'name': 'head', 'supercategory': 'person'}]},
              open(out / '_annotations.coco.json', 'w'))
    return len(images), len(anns)

A, B = voc_root('PartA'), voc_root('PartB')
trainval = [(A, s) for s in ids(A, 'trainval')] + [(B, s) for s in ids(B, 'trainval')]
random.Random(0).shuffle(trainval)
n_val = len(trainval) // 10
D = W / 'heads'
print('train', to_coco(trainval[n_val:], D / 'train'))
print('valid', to_coco(trainval[:n_val], D / 'valid'))
print('test_A (classroom CCTV)', to_coco([(A, s) for s in ids(A, 'test')], W / 'heads_testA/test'))
print('test_B (web)', to_coco([(B, s) for s in ids(B, 'test')], W / 'heads_testB/test'))
shutil.copytree(W / 'heads_testA/test', D / 'test', dirs_exist_ok=True)

# 3. Fine-tune RF-DETR Nano at 640 px.
from rfdetr import RFDETRNano
import numpy as np
from PIL import Image
EPOCHS = 80   # upper bound; early stopping on the EMA val mAP (patience 20) only ends a clear plateau
RES = 640   # was 512 in Colab: small back-row heads get more pixels (SCUT-HEAD Part A mean 34 heads/image)
model = RFDETRNano()
model.train(dataset_dir=str(D), epochs=EPOCHS, batch_size='auto', lr=1e-4, resolution=RES,
            output_dir=str(TRAIN), checkpoint_interval=5, early_stopping=True, early_stopping_patience=20,
            notes={'project': 'SAKSHI SIH26245', 'data': 'SCUT-HEAD A+B trainval'})
head = None

def counts(split_dir, thr_list):
    ann = json.load(open(f'{split_dir}/_annotations.coco.json'))
    gt = {i['id']: 0 for i in ann['images']}
    for a in ann['annotations']:
        gt[a['image_id']] += 1
    pred = {t: [] for t in thr_list}; truth = []
    for im in ann['images']:
        det = head.predict(Image.open(f"{split_dir}/{im['file_name']}").convert('RGB'), threshold=min(thr_list))
        for t in thr_list:
            pred[t].append(int((det.confidence >= t).sum()))
        truth.append(gt[im['id']])
    return np.array(truth), {t: np.array(v) for t, v in pred.items()}

thrs = [round(x, 2) for x in np.arange(0.2, 0.75, 0.01)]
# Threshold chosen on the classroom (Part A) images of valid only: that is the deployment domain.
va = json.load(open(D / 'valid' / '_annotations.coco.json'))
keep = {i['id'] for i in va['images'] if i['file_name'].startswith(A.parent.name + '_')}
VA = W / 'valid_A'; VA.mkdir(exist_ok=True)
for i in va['images']:
    if i['id'] in keep:
        shutil.copy(D / 'valid' / i['file_name'], VA / i['file_name'])
json.dump({'images': [i for i in va['images'] if i['id'] in keep], 'annotations': [a for a in va['annotations'] if a['image_id'] in keep],
           'categories': va['categories']}, open(VA / '_annotations.coco.json', 'w'))
print('valid Part A images', len(keep))

def pick(ckpts):
    """(valid MAE, checkpoint, threshold, MAE by threshold) of the checkpoint with the lowest Part A valid count MAE."""
    global head
    best = None
    for ck in ckpts:
        head = RFDETRNano(pretrain_weights=ck, resolution=RES)
        gt_v, pv = counts(str(VA), thrs)
        mae_v = {t: float(np.abs(pv[t] - gt_v).mean()) for t in thrs}
        t = min(mae_v, key=mae_v.get)
        print('checkpoint', ck, 'valid A MAE', round(mae_v[t], 3), 'thr', t, flush=True)
        if best is None or mae_v[t] < best[0]:
            best = (mae_v[t], ck, t, mae_v)
    return best

stage1 = pick(sorted(glob.glob(str(TRAIN / 'checkpoint*.pth'))))

# 3b. Second stage: Part A train images only (deployment domain), low LR, from the chosen stage-1 checkpoint.
stage2 = None
try:
    tr = json.load(open(D / 'train' / '_annotations.coco.json'))
    ka = {i['id'] for i in tr['images'] if i['file_name'].startswith(A.parent.name + '_')}
    D2 = W / 'heads_A'; (D2 / 'train').mkdir(parents=True, exist_ok=True)
    for i in tr['images']:
        if i['id'] in ka:
            shutil.copy(D / 'train' / i['file_name'], D2 / 'train' / i['file_name'])
    json.dump({'images': [i for i in tr['images'] if i['id'] in ka], 'annotations': [a for a in tr['annotations'] if a['image_id'] in ka],
               'categories': tr['categories']}, open(D2 / 'train' / '_annotations.coco.json', 'w'))
    shutil.copytree(VA, D2 / 'valid', dirs_exist_ok=True)
    shutil.copytree(VA, D2 / 'test', dirs_exist_ok=True)   # rfdetr wants a test split; valid stands in, never reported
    print('stage-2 Part A train images', len(ka), flush=True)
    m2 = RFDETRNano(pretrain_weights=stage1[1], resolution=RES)
    m2.train(dataset_dir=str(D2), epochs=20, batch_size='auto', lr=3e-5, resolution=RES, output_dir=str(W / 'train_A'),
             checkpoint_interval=2, early_stopping=True, early_stopping_patience=6,
             notes={'project': 'SAKSHI SIH26245', 'data': 'SCUT-HEAD Part A train (stage 2)'})
    stage2 = pick(sorted(glob.glob(str(W / 'train_A' / 'checkpoint*.pth'))))
except Exception as e:  # stage 2 is optional: stage 1 stays the model if it fails
    print('stage 2 failed:', repr(e), flush=True)
chosen = stage2 if stage2 and stage2[0] < stage1[0] else stage1
_, best, thr, mae_v = chosen
print('chosen checkpoint:', best, 'thr', thr, flush=True)
head = RFDETRNano(pretrain_weights=best, resolution=RES)
res = {'chosen_threshold': thr, 'valid_mae_by_threshold': mae_v, 'resolution': RES, 'epochs': EPOCHS, 'threshold_split': 'valid (Part A classroom images only)', 'valid_A_images': len(keep),
       'checkpoint': Path(best).name, 'checkpoint_rule': 'lowest Part A valid count MAE over all saved checkpoints',
       'stage1_valid_mae': round(stage1[0], 3), 'stage2_valid_mae': round(stage2[0], 3) if stage2 else None,
       'stage': 2 if chosen is stage2 else 1}
for name, d in [('test_A_classroom', W / 'heads_testA/test'), ('test_B_web', W / 'heads_testB/test')]:
    gt, p = counts(str(d), [thr])
    res[name] = {'images': len(gt), 'mean_heads': float(gt.mean()), 'count_mae': float(np.abs(p[thr] - gt).mean()),
                 'count_mae_pct': float((np.abs(p[thr] - gt) / np.maximum(gt, 1)).mean() * 100)}
try:
    res['test_A_coco_metrics'] = {k: float(v) for k, v in head.evaluate(dataset_dir=str(D), split='test').items()}
except Exception as e:
    res['test_A_coco_metrics'] = f'evaluate() failed: {e!r}'
res['gpu'] = subprocess.run("nvidia-smi --query-gpu=name --format=csv,noheader", shell=True, capture_output=True, text=True).stdout.strip()
json.dump(res, open(OUT / 'head_metrics.json', 'w'), indent=2, default=str)
print(json.dumps(res, indent=2, default=str))

# 5. Export ONNX (head + COCO person model) into /kaggle/working/out.
p = head.export(output_dir=str(W / 'export_head'), format='onnx', fp16=False)
shutil.copy(p, OUT / 'rfdetr_nano_head.onnx')
coco = RFDETRNano()
p = coco.export(output_dir=str(W / 'export_coco'), format='onnx', fp16=False)
shutil.copy(p, OUT / 'rfdetr_nano_coco.onnx')
sh(f"cd {OUT} && sha256sum rfdetr_nano_*.onnx head_metrics.json | tee SHA256SUMS && ls -la")
print("FINETUNE_DONE")

# 6. Optional: the measured run in this same session (one kernel does everything; nobody has to be online when
#    training ends). The repo is cloned now, so fixes pushed while training ran are used. Model output is already safe.
THEN_PIPELINE = False
if THEN_PIPELINE:
    sh("rm -rf /tmp/sakshi && git clone -q --depth 1 https://github.com/nevil-sanish/SIH26245.git /tmp/sakshi")
    sh("cd /tmp/sakshi && python scripts/kaggle_pipeline.py", check=False)
