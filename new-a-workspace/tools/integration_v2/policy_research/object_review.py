"""ELF function bytes/relative relocations, static slots only; never load."""
from pathlib import Path
import struct,re,subprocess
from intel_experiment import require
from hybrid.static import elf

def core_relocations(path,sections):
    # Compare semantic roots/access paths rather than object-local BTF IDs.
    # Kernel type layouts come from the same hashed vmlinux BTF/header.
    btf=sections['.BTF'];header=struct.unpack_from('<HBB5I',btf)
    strings=btf[header[3]+header[6]:header[3]+header[6]+header[7]]
    string=lambda offset:strings[offset:strings.index(0,offset)].decode()
    raw=subprocess.check_output(['bpftool','btf','dump','file',str(path),'format','raw'],text=True)
    roots={int(i):(kind,name,re.sub(r'type_id=\d+','type_id=REF',tail))for i,kind,name,tail in re.findall(r"^\[(\d+)\] (\w+) '([^']*)'(.*)$",raw,re.M)}
    ext=sections['.BTF.ext'];h=struct.unpack_from('<HBB7I',ext);start=h[3]+h[8];end=start+h[9]
    if start==end:return {}
    size=struct.unpack_from('<I',ext,start)[0];require(size==16,'Unexpected CO-RE record ABI');offset=start+4;result={}
    while offset<end:
        section,count=struct.unpack_from('<II',ext,offset);offset+=8;entries=[]
        for _ in range(count):
            instruction,tid,access,kind=struct.unpack_from('<IIII',ext,offset);offset+=size
            require(tid in roots,'Unresolved CO-RE root type')
            entries.append((instruction,kind,roots[tid],string(access)))
        result[string(section)]=entries
    require(offset==end,'CO-RE bounds differ');return result

def functions(path):
    data=Path(path).read_bytes();head=struct.unpack_from('<16sHHIQQQIHHHHHH',data)
    sections=[struct.unpack_from('<IIQQQQIIQQ',data,head[6]+i*head[11])for i in range(head[12])]
    raw=lambda s:data[s[4]:s[4]+s[5]]
    string=lambda tab,pos:tab[pos:tab.index(0,pos)].decode()
    names=raw(sections[head[13]]);contents,relocs=elf(path);result={};core=core_relocations(path,contents)
    for table in sections:
        if table[1]!=2:continue
        strings=raw(sections[table[6]])
        for off in range(0,table[5],table[9]):
            name,info,other,section,start,size=struct.unpack_from('<IBBHQQ',raw(table),off)
            if info&15!=2 or not size or not 0<section<len(sections):continue
            sec=string(names,sections[section][0]);symbol=string(strings,name)
            if not (sections[section][2]&4):continue
            result[symbol]=dict(section=sec,bytes=contents[sec][start:start+size].hex(),relocations=[(a-start,b,c)for a,b,c in relocs.get(sec,[])if start<=a<start+size],core_relocations=[(a-start,b,c,d)for a,b,c,d in core.get(sec,[])if start<=a<start+size])
    return result

def changed(a,b,added=()):
    left,right=functions(a),functions(b);require(set(right)-set(left)==set(added) and not(set(left)-set(right)),'ELF executable function inventory differs')
    return [n for n in left if left[n]!=right[n]]+list(added)

def summary(path):
    result={}
    for name,value in functions(path).items():
        b=bytes.fromhex(value['bytes']);helpers={};branches=0
        for i in range(0,len(b),8):
            op,regs,off,imm=struct.unpack_from('<BBhi',b,i)
            if op==0x85 and regs>>4==0:helpers[str(imm)]=helpers.get(str(imm),0)+1
            if op&7 in [5,6]and op&0xf0 not in [0,0x80,0x90]:branches+=1
        result[name]=dict(section=value['section'],slots=len(b)//8,conditional_branches=branches,static_helpers=helpers)
    return result
