"""Package completed project evidence; large runnable image stays separate."""
from pathlib import Path
import hashlib,json,zipfile

ROOT=Path(__file__).resolve().parents[1]
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while chunk:=f.read(2**20):h.update(chunk)
    return h.hexdigest()

def main():
    required=['results/summary.json','results/verification.json','results/audit.json',
              'output/documents/BOLT对齐预算优化设计与实验报告.doc']
    for name in required:assert (ROOT/name).is_file(),name
    images=list((ROOT/'output').glob('*docker*.tar.gz'))
    assert len(images)==1,'Keep one final Docker image in output/'
    image=images[0]
    (ROOT/'output/DOCKER_IMAGE_SHA256.txt').write_text(digest(image)+'  '+image.name+'\n',newline='\n')
    files=[]
    for name in ['README.md','LLVM_REVISION','Dockerfile','.dockerignore','.gitignore','.gitattributes','requirements-report.txt']:
        files.append(ROOT/name)
    for directory in ['patches','scripts','workloads','docs','results','output/documents','.github/workflows']:
        files.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    files.append(ROOT/'output/DOCKER_IMAGE_SHA256.txt')
    manifest={p.relative_to(ROOT).as_posix():digest(p) for p in files if p.name!='delivery_manifest.json'}
    manifest['docker_image']={'filename':image.name,'sha256':digest(image),'bytes':image.stat().st_size}
    mp=ROOT/'results/delivery_manifest.json';mp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8',newline='\n')
    files=[p for p in files if p!=mp]+[mp]
    dest=ROOT/'output/BOLT课程项目提交包.zip'
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        for p in files:
            info=zipfile.ZipInfo.from_file(p,arcname='bolt-layout-optimization/'+p.relative_to(ROOT).as_posix())
            info.create_system=3;info.compress_type=zipfile.ZIP_DEFLATED
            with p.open('rb') as f:executable=f.read(4)==b'\x7fELF'
            info.external_attr=(0o100755 if executable else 0o100644)<<16
            z.writestr(info,p.read_bytes())
    print(dest)
    print('Docker image:',image.name,'SHA256:',manifest['docker_image']['sha256'])

if __name__=='__main__':main()
