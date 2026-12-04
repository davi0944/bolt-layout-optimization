"""Create a Word design/experiment report only from completed run evidence."""
from pathlib import Path
import json
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT

ROOT=Path(__file__).resolve().parents[1]

def main():
    results=ROOT/'results'
    data=json.loads((results/'summary.json').read_text())
    checks=json.loads((results/'verification.json').read_text())
    env=json.loads((results/'environment.json').read_text())
    audit=json.loads((results/'audit.json').read_text())
    raw=[json.loads(l) for l in (results/'raw.jsonl').read_text().splitlines()]
    assert all(x['verified'] for x in raw)
    assert all(x['passed'] for x in checks)
    d=Document();s=d.sections[0]
    s.page_width=Inches(8.5);s.page_height=Inches(11)
    s.left_margin=s.right_margin=s.top_margin=s.bottom_margin=Inches(1)
    for name,size in [('Normal',12),('Title',18),('Heading 1',15),('Heading 2',12),('Caption',10)]:
        st=d.styles[name];st.font.name='Times New Roman';st.font.size=Pt(size);st.font.color.rgb=RGBColor(0,0,0)
        f=st.element.get_or_add_rPr().get_or_add_rFonts();f.set(qn('w:eastAsia'),'宋体')
        for key in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:f.attrib.pop(qn('w:'+key),None)
        st.paragraph_format.space_after=Pt(6);st.paragraph_format.line_spacing=1.1
    for name in ['Heading 1','Heading 2']:
        d.styles[name].font.bold=True;d.styles[name].paragraph_format.space_before=Pt(12)
    for b in d.styles['Title'].element.xpath('./w:pPr/w:pBdr'):b.getparent().remove(b)
    p=d.add_paragraph('LLVM BOLT 对齐预算优化\n设计与实验报告','Title');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p=d.add_paragraph('课程：系统优化\n姓名：朱季阳    学号：51295903\n方案、实现与实验：AI 辅助\n基线核对日期：2026年12月3日\n报告整理日期：2026年12月4日');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    d.add_heading('摘要',1)
    best={x['case']:x for x in data if x['variant']=='budget'}
    d.add_paragraph('本项目针对 BOLT 基本块对齐的累计填充提出预算启发式，在候选热度集中、累计申请超预算等条件满足时，将对齐机会优先分配给高频候选。项目固定 LLVM 主线提交，提供原版与修改版工具、源码 patch、Docker 镜像和可复现实验脚本。'+''.join(f"{k} 模式下相对原版的中位数加速比为 {v['speedup']:.3f} 倍。" for k,v in best.items())+'加速比小于 1 表示回退，不能省略不利结果。')
    d.add_paragraph(f'实际计时记录 {len(raw)} 条，功能与布局检查记录 {len(checks)} 条。计时基于 GitHub 托管 Linux 环境，含进程启动开销。项目未证明所有程序的语义等价性或触发负载的普遍性能收益。')
    source=(ROOT/'docs/design.md').read_text(encoding='utf-8')
    for line in source.splitlines():
        if not line or line.startswith('# ') or line.startswith('实验的实际通过情况'):continue
        if line.startswith('## '):d.add_heading(line[3:],1)
        else:d.add_paragraph(line.replace('`','').replace('评估前必须记录版本；','本次实验固定并记录该版本；'))
    d.add_heading('实际实验结果',1)
    d.add_paragraph('以下数据直接取自 results/summary.json。每个模式比较 stock、disabled、budget 三种变体；11 次测量采用固定种子随机交错，输出在每次计时后校验。')
    for effect in audit['strategy_effects']:
        d.add_paragraph(f"{effect['case']} 的预算日志中，{effect['functions_with_pruning']} 个函数实际筛掉候选，共减少 {effect['candidates_pruned']} 个对齐申请；.text {'发生变化' if effect['text_changed'] else '保持一致'}。")
    d.add_paragraph(f"独立审计复算了 {audit['raw_count']} 条计时、{audit['summary_groups']} 组汇总，并确认 {len(audit['layout_identities'])} 组布局对照的 .text 内容、起始虚拟地址与大小一致。原版和关闭选项的对照用于验证默认行为；无 profile、关闭对齐、未超预算和小函数的对照用于验证回退条件。")
    table=d.add_table(rows=1,cols=6);table.autofit=False
    widths=[1.15,0.95,1.0,1.45,0.8,1.15]
    for column,width in zip(table.columns,widths):column.width=Inches(width)
    headers=['模式','变体','中位数/ms','范围/ms','加速比','.text字节']
    for c,h in zip(table.rows[0].cells,headers):c.text=h
    for row in data:
        vals=[{'skew':'偏斜','uniform':'均匀','single':'单操作','shifted_uniform':'分布漂移'}.get(row['case'],row['case']),{'stock':'原版','disabled':'关闭选项','budget':'预算8%'}.get(row['variant'],row['variant']),f"{row['median_s']*1000:.2f}",f"{row['min_s']*1000:.2f}–{row['max_s']*1000:.2f}",f"{row['speedup']:.3f}",str(row['text_bytes'])]
        for c,v in zip(table.add_row().cells,vals):c.text=v
    for i,row in enumerate(table.rows):
        trpr=row._tr.get_or_add_trPr();trpr.append(OxmlElement('w:cantSplit'))
        if i==0:trpr.append(OxmlElement('w:tblHeader'))
        for ci,c in enumerate(row.cells):
            c.width=Inches(widths[ci])
            tcpr=c._tc.get_or_add_tcPr()
            borders=OxmlElement('w:tcBorders')
            for edge in ['top','left','bottom','right']:
                el=OxmlElement('w:'+edge);el.set(qn('w:val'),'single');el.set(qn('w:sz'),'4');el.set(qn('w:color'),'D9D9D9');borders.append(el)
            tcpr.append(borders)
            if i==0:
                shd=OxmlElement('w:shd');shd.set(qn('w:fill'),'E6E6E6');tcpr.append(shd)
            for p in c.paragraphs:
                if ci>=2:p.alignment=WD_ALIGN_PARAGRAPH.RIGHT
                if i==0:p.paragraph_format.keep_with_next=True
                p.paragraph_format.space_after=Pt(4);p.paragraph_format.space_before=Pt(4)
                for r in p.runs:r.font.size=Pt(10);r.bold=i==0
    d.add_paragraph().add_run().add_picture(str(results/'layout_results.png'),width=Inches(6.4))
    caption=d.add_paragraph('图1  运行时间与发射代码体积对比','Caption');caption.alignment=WD_ALIGN_PARAGRAPH.CENTER
    d.add_paragraph('表中范围为最小值到最大值；单次运行环境和噪声限制见正文。各模式属于何种触发条件，需要同时读取对应 BOLT 日志及 .text 对照，不能仅凭 skew、uniform、single 的名称判断。')
    d.add_paragraph('结果支持将该选项作为代码节体积的实验性控制手段。偏斜场景有实际布局变化，但本次计时没有证明稳定运行时间收益；均匀与单操作场景的机器代码一致，其微小耗时差异不能解释为优化效果。选项维持默认关闭。')
    d.add_heading('运行环境与证据定位',1)
    d.add_paragraph('系统：'+env['platform']+'；固定亲和性：'+str(env['affinity'])+'；LLVM 提交：'+env['llvm_revision']+'。完整 CPU 信息与工具版本保存在 environment.json。')
    model=next((line.split(':',1)[1].strip() for line in env['cpu'].splitlines() if line.startswith('model name')),'见环境记录')
    d.add_paragraph('CPU：'+model+'；编译器：'+env['compiler'].splitlines()[0]+'。')
    d.add_paragraph('raw.jsonl 为逐次计时，verification.json 为校验记录，work/ 中保存生成源文件、profile、优化后二进制及 .text 摘要；各 BOLT 调用日志保留在 results 根目录。此文档未把尚未运行的额外测试写作已经通过。')
    d.add_heading('参考资料',1)
    for name,url in [('LLVM BOLT 官方说明','https://github.com/llvm/llvm-project/blob/'+env['llvm_revision']+'/bolt/README.md'),('LLVM MC 对齐参数的零值语义','https://github.com/llvm/llvm-project/blob/'+env['llvm_revision']+'/llvm/lib/MC/MCObjectStreamer.cpp'),('固定基线 Aligner.cpp','https://github.com/llvm/llvm-project/blob/'+env['llvm_revision']+'/bolt/lib/Passes/Aligner.cpp'),('本项目源码、Docker 与实验','https://github.com/davi0944/bolt-layout-optimization')]:
        p=d.add_paragraph();hyp=OxmlElement('w:hyperlink');hyp.set(qn('r:id'),p.part.relate_to(url,RT.HYPERLINK,is_external=True));r=OxmlElement('w:r');t=OxmlElement('w:t');t.text=name;r.append(t);hyp.append(r);p._p.append(hyp)
    d.core_properties.author='朱季阳';d.core_properties.title='LLVM BOLT 对齐预算优化设计与实验报告'
    out=ROOT/'output'/'documents';out.mkdir(parents=True,exist_ok=True)
    path=out/'BOLT对齐预算优化设计与实验报告.docx';d.save(path)
    import zipfile
    with zipfile.ZipFile(path) as z:
        assert not any(x.startswith(('word/header','word/footer')) for x in z.namelist())
    print(path)

if __name__=='__main__':main()
