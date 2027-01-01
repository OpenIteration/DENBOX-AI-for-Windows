"""Compatibility doctor (DNA V6: VIS-02, VIS-14, FLEX-01/02/04). Looks at a model folder on this Mac and says, in one report,
everything that stands between it and a working model in DENBOX AI, each with a stable code and what to do about it.

It only reads. Nothing from the folder is imported, executed, converted or sent anywhere: not Python files, not the model
card's commands, not a chat template. Every read is bounded (header sizes, counts, string lengths, number of files), so a
damaged or hostile file gives a finding instead of a crash or a huge allocation. The report names files only relative to the
folder and the folder only by its name, so it can be saved and shared without private paths or config values.
"""
import datetime, itertools, json, os, pathlib, re, stat, struct

SCHEMA = 1
MAX_FILES = 20000                 # files looked at in one folder
MAX_JSON = 64 * 2**20             # config, index and tokenizer files read whole only up to this size
MAX_ST_HEADER = 100 * 2**20       # safetensors JSON header
MIN_FREE = 500 * 10**6            # bytes on this Mac's disk below which no model is added: its record and its test are written there
MAX_CARD = 256 * 1024             # model card text read for its license line
GGUF_MAX_KV = 65536
GGUF_MAX_TENSORS = 1 << 20
GGUF_MAX_STRING = 16 * 2**20
GGUF_MAX_HEADER = 512 * 2**20     # bytes of GGUF metadata walked before giving up

ST_DTYPES = {'BOOL': 1, 'U8': 1, 'I8': 1, 'F8_E4M3': 1, 'F8_E5M2': 1, 'F8_E8M0': 1, 'U16': 2, 'I16': 2, 'F16': 2, 'BF16': 2,
             'U32': 4, 'I32': 4, 'F32': 4, 'U64': 8, 'I64': 8, 'F64': 8}
MLX_UNREAD = {'F8_E5M2', 'F64'}   # known to safetensors, but not read by the pinned MLX (tests/test_lying.py asks it)
TOKENIZERS = ('tokenizer.json', 'tokenizer.model', 'tiktoken.model', 'spiece.model', 'vocab.txt')
PROCESSORS = ('preprocessor_config.json', 'processor_config.json', 'image_processor_config.json')
TEMPLATES = ('chat_template.jinja', 'chat_template.json')
PICKLES = ('.bin', '.pt', '.pth', '.pkl', '.ckpt')
SHARD = re.compile(r'^(.*)-(\d{5})-of-(\d{5})\.safetensors$')
GGUF_SHARD = re.compile(r'^(.*)-(\d{5})-of-(\d{5})\.gguf$', re.I)
UNFINISHED = ('.incomplete', '.part', '.partial', '.crdownload', '.download', '.aria2')   # what browsers and download programs leave until they are done
SHELL = re.compile(r'(?m)^\s*(\$ |pip3? install|python3? |bash |sh |curl |wget |git clone|chmod |sudo )')

# What the pinned llama.cpp (package/llama.command) reads, from its source at v1.2.0. Number types: id: (name, numbers in a block, bytes
# of a block). File types: the label a quantized file carries. Architectures: src/llama-arch.cpp; those that do not chat are apart.
GGUF_TYPES = {0: ('F32', 1, 4), 1: ('F16', 1, 2), 2: ('Q4_0', 32, 18), 3: ('Q4_1', 32, 20), 6: ('Q5_0', 32, 22), 7: ('Q5_1', 32, 24), 8: ('Q8_0', 32, 34), 9: ('Q8_1', 32, 36),
              10: ('Q2_K', 256, 84), 11: ('Q3_K', 256, 110), 12: ('Q4_K', 256, 144), 13: ('Q5_K', 256, 176), 14: ('Q6_K', 256, 210), 15: ('Q8_K', 256, 292),
              16: ('IQ2_XXS', 256, 66), 17: ('IQ2_XS', 256, 74), 18: ('IQ3_XXS', 256, 98), 19: ('IQ1_S', 256, 50), 20: ('IQ4_NL', 32, 18), 21: ('IQ3_S', 256, 110),
              22: ('IQ2_S', 256, 82), 23: ('IQ4_XS', 256, 136), 24: ('I8', 1, 1), 25: ('I16', 1, 2), 26: ('I32', 1, 4), 27: ('I64', 1, 8), 28: ('F64', 1, 8),
              29: ('IQ1_M', 256, 56), 30: ('BF16', 1, 2), 34: ('TQ1_0', 256, 54), 35: ('TQ2_0', 256, 66), 39: ('MXFP4', 32, 17), 40: ('NVFP4', 64, 36),
              41: ('Q1_0', 128, 18), 42: ('Q2_0', 64, 18), 43: ('F8_E4M3', 1, 1), 143: ('PTQ1_0', 128, 28)}
GGUF_FILES = {0: 'F32', 1: 'F16', 2: 'Q4_0', 3: 'Q4_1', 7: 'Q8_0', 8: 'Q5_0', 9: 'Q5_1', 10: 'Q2_K', 11: 'Q3_K_S', 12: 'Q3_K_M', 13: 'Q3_K_L', 14: 'Q4_K_S', 15: 'Q4_K_M',
              16: 'Q5_K_S', 17: 'Q5_K_M', 18: 'Q6_K', 19: 'IQ2_XXS', 20: 'IQ2_XS', 21: 'Q2_K_S', 22: 'IQ3_XS', 23: 'IQ3_XXS', 24: 'IQ1_S', 25: 'IQ4_NL', 26: 'IQ3_S',
              27: 'IQ3_M', 28: 'IQ2_S', 29: 'IQ2_M', 30: 'IQ4_XS', 31: 'IQ1_M', 32: 'BF16', 36: 'TQ1_0', 37: 'TQ2_0', 38: 'MXFP4', 39: 'NVFP4', 40: 'Q1_0', 41: 'Q2_0',
              42: 'F8_E4M3', 143: 'PTQ1_0'}
GGUF_ARCHS = set('''
    llama llama4 deci falcon grok gpt2 gptj gptneox mpt baichuan starcoder refact bloom stablelm qwen qwen2 qwen2moe qwen2vl sensenova_u1 qwen3 flint
    qwen3moe clover_moe qwen3next qwen3vl qwen3vlmoe qwen35 qwen35moe qwen4exp phi2 phi3 phimoe plamo plamo2 plamo3 codeshell orion internlm2 minicpm
    minicpm3 gemma gemma2 gemma3 gemma3n gemma4 starcoder2 mamba mamba2 maple jamba falcon-h1 xverse command-r cohere2 cohere2moe dbrx olmo olmo2
    olmoe muse-glimmer muse-spark openelm arctic deepseek deepseek2 deepseek2-ocr deepseek32 deepseek4 deepseek41 xing4_0 chatglm glm4 glm4moe glm-dsa
    bitnet t5 jais jais2 nemotron nemotron_h nemotron_h_moe metis16 exaone exaone4 exaone-moe rwkv6 rwkv6qwen2 rwkv7 arwkv7 granite granitemoe
    granitehybrid graniteswitch granite_swa chameleon plm bailingmoe bailingmoe2 bailingmoe3 dots1 dots3note arcee afmoe minicpm5_moe laguna ernie4_5
    ernie4_5-moe hunyuan-moe hunyuan-dense hunyuan_vl hy_v3 hy_v4 hy_v4_flash smollm3 gpt-oss lfm2 lfm2moe lfm3 zaya1 dream smallthinker llada
    llada-moe seed_oss grovemoe apertus minimax-01 hrm_text limite minimax-m2 minimax-m3 cogvlm rnd1 pangu-embedded mistral3 mistral4 mistral-large4
    paddleocr mimo2 step35 spark2_5 maincoder maion-coder kimi-linear kimi-k3 kimi-k31 raon1 glm5-next talkie mellum nanbeige k2-horizon beam ergo
    bienenelfe1 kolibri1 ricursive inkling2 inkling2_loop domynedge
'''.split())
GGUF_NOT_CHAT = set('''
    clip bert modern-bert nomic-bert nomic-bert-moe neo-bert jina-bert-v2 jina-bert-v3 eurobert gemma-embedding gemma-embedding2 llama-embed t5encoder
    wavtokenizer-dec gemma4-assistant eagle3 dflash cohere_asr_v2 qwen3tts pockettts moshi zonos3 kokoro tiny-voca clef clef-omni clef2 vllm-decision2
'''.split())

# Picture parts (projectors, "mmproj" files): the kinds that belong to an architecture, by the engine's own conversion scripts
# (conversion/*.py at v1.2.0). The engine itself compares only the width, and models of different kinds can have the same one.
PROJECTORS = {'qwen2vl': {'qwen2vl_merger', 'qwen2.5vl_merger'}, 'gemma3': {'gemma3'}, 'gemma4': {'gemma4v'}, 'llama4': {'llama4'},
              **dict.fromkeys(('qwen3vl', 'qwen3vlmoe', 'qwen35', 'qwen35moe'), {'qwen3vl_merger'})}

# What each code means for the owner, and what to do. The text is fixed here; findings only add names and numbers.
ACTIONS = {
    'WEIGHTS_MISPLACED': 'Choose the folder that holds model.safetensors (or model-00001-of-…) directly. Adapter-only folders and weights in subfolders are not loaded.',
    'FOLDER_ABOVE': 'Choose the folder with the model itself. Nothing has to be downloaded again.',
    'NOT_ALLOWED': 'Select it in Finder, choose Get Info, and allow yourself to read it under Sharing & Permissions. Then press Check again.',
    'FOLDER_UNREADABLE': 'Choose the model folder itself (the one holding config.json), and check that it can be opened in Finder.',
    'FORMAT_UNKNOWN': 'Choose a folder with an MLX model in safetensors format, or a GGUF file. Hugging Face lists many MLX models under mlx-community.',
    'UNSAFE_FORMAT': 'Use a safetensors version of this model. Pickle files can run code when loaded, so DENBOX AI never loads them.',
    'ENGINE_MISSING': 'Download DENBOX AI again, or look for an MLX version of the same model in Preferences, Models (search its name).',
    'CONFIG_INVALID': 'Download the model again: its config.json is damaged or missing.',
    'ARCH_UNRECOGNIZED': 'This architecture is not in the built-in engine. A later DENBOX AI with a newer runtime may add it; until then choose a model of a supported family.',
    'LIBRARY_LEFT_OUT': 'Choose another model, for example one of those that Preferences, Models recommends.',
    'CUSTOM_CODE': 'Choose a version that works without the publisher\'s own Python code. DENBOX AI never runs code that comes with a model.',
    'INTEGRITY_FAILED': 'Download the damaged file again. If it keeps failing, the files on Hugging Face may be incomplete.',
    'NUMBERS_UNREAD': 'Look for an MLX version of the same model in Preferences, Models (search its name).',
    'FOLDER_NAME': 'Rename that folder in Finder, or move the model to another one, then choose it again.',
    'COMPANION_MISSING': 'Download the missing file(s) from the same model page and put them in this folder.',
    'TOKENIZER_MISMATCH': 'Check that the tokenizer files belong to this exact model; answers may not stop where they should.',
    'TEMPLATE_MISSING': 'Answers may be badly formatted. Prefer a version whose tokenizer_config.json has a chat_template.',
    'VISION_INCOMPLETE': 'Pictures stay off for this model. Add the picture processor file from the same model page to use them.',
    'MEMORY_ADMISSION_DENIED': 'Choose a smaller or more compressed version (for example 4-bit) of this model.',
    'LICENSE_UNKNOWN': 'Read the model page for its license before sharing anything you make with it. DENBOX AI does not decide this for you.',
    'CARD_COMMANDS': 'Nothing to do: DENBOX AI shows the model card as text and never runs commands written in it.',
    'CODE_IGNORED': 'Nothing to do: DENBOX AI never runs code that comes with a model.',
    'PICKLE_IGNORED': 'Nothing to do: the safetensors files are used and the pickle files are never opened.',
    'INDEX_IGNORED': 'Nothing to do. If the model later does not load, download it again.',
    'NOT_A_MODEL': 'Choose the GGUF file of a chat model. Its name often ends in Instruct or Chat and the compression, for example Q4_K_M.',
    'SEVERAL_MODELS': 'Choose the one .gguf file you want to use instead of the folder. For a model in parts, choose its first part.',
    'PROJECTOR_REFUSED': 'Text works without it. For pictures, put the mmproj file from the page of this same model beside it, and add the model again.',
    'LINK_OUTSIDE': 'Choose the folder in which the files really are, or copy them here in place of the links. DENBOX AI opens nothing outside the folder you choose.',
    'LINK_BROKEN': 'Put the missing file there, or download it again into this folder, then press Check again.',
    'FILE_ODD': 'Remove it from the folder, or download the model again. DENBOX AI did not open it.',
    'CHANGED': 'Wait until the download or copy is finished, then press Check again. Nothing was added.',
    'DOWNLOAD_UNFINISHED': 'If files are missing, let the download finish or start it again, then press Check again.',
    'NO_SPACE': 'Empty the Trash or move large files away, then press Check again. The model itself stays where it is and is not copied.',
    'SIZE_DIFFERS': 'Compare the sizes with the model page if the test on this Mac fails, and download again what differs.',
    'TOO_MANY_FILES': 'Choose the model folder itself rather than a folder that holds many models.',
}


def _f(code, level, text, **extra):
    return dict(code=code, level=level, text=text, action=ACTIONS[code], **extra)


def _safe(s, n=80):
    """A short printable version of a name taken from a file, so a report never carries control characters or huge strings."""
    s = ''.join(ch for ch in str(s) if ch.isprintable())
    return s if len(s) <= n else s[:n] + '…'


def _links(folder, names, chosen=None):
    """(names of ordinary files, findings). A link may lead only to a file in the folder itself, or, in a Hugging Face download cache, to
    the store of the same model (…/snapshots/<revision>/name leads to …/blobs/<hash>). Nothing it finds is opened. chosen: the one file
    the owner picked by hand, which may be a link."""
    base = folder.resolve(); snap = next((p for p in (base, *base.parents) if p.parent.name == 'snapshots'), None); blobs = snap and snap.parent.parent / 'blobs'
    fine, out, gone, odd = [], [], [], []
    for n in names:
        p = folder / n
        try: real = p.resolve(); kind = p.stat().st_mode
        except (OSError, RuntimeError): gone.append(n); continue
        if n != chosen and not real.is_relative_to(base) and real.parent != blobs: out.append(n)
        elif stat.S_ISDIR(kind): continue
        elif not stat.S_ISREG(kind): odd.append(n)
        else: fine.append(n)
    say = lambda l: ', '.join(_safe(n, 60) for n in sorted(l)[:3]) + (' and %d more' % (len(l) - 3) if len(l) > 3 else '')
    return fine, [_f(c, 'blocker', t % say(l)) for l, c, t in ((out, 'LINK_OUTSIDE', 'The folder holds links to files outside of it: %s.'), (gone, 'LINK_BROKEN', 'The folder holds links to files that are not there: %s.'),
                                                              (odd, 'FILE_ODD', 'The folder holds something that is not an ordinary file: %s.')) if l]


def mark(folder):
    """What the files of a folder (or one GGUF file with its parts and picture part) look like now: size, time and place on the disk. Two
    marks that differ mean that something was written in between."""
    folder = pathlib.Path(folder); seen = {}
    try:
        if not folder.is_dir(): parts, seen, folder = _parts(folder.name), {'': _look(folder)}, folder.parent
        for root, dirs, files in os.walk(folder) if not seen else [(folder, [], [p for p in os.listdir(folder) if p in parts or 'mmproj' in p.lower() and p.lower().endswith('.gguf')])]:
            dirs[:] = [d for d in dirs if not d.startswith('.')]
            for f in files:
                if not f.startswith('.') and len(seen) <= MAX_FILES: seen[os.path.join(root, f)] = _look(os.path.join(root, f))
    except OSError: pass
    return seen


def _look(p):
    try: s = os.stat(p); return s.st_size, s.st_mtime_ns, s.st_ino, s.st_dev
    except OSError: return None


def changed(): return _f('CHANGED', 'blocker', 'The files changed while they were being checked.')


def _stub(p):
    """What a file with a model's name really is, if it is one of the two things that are often saved in its place, or ''."""
    try:
        with open(p, 'rb') as r: head = r.read(64)
    except OSError: return ''
    if head.startswith(b'version https://git-lfs'): return 'is only a placeholder of Git (LFS), not the file itself'
    return 'is a web page, not a model file' if re.match(rb'\s*<(!doctype|html|\?xml)', head, re.I) else ''


def own_code(folder):
    """[(file, what)] for every settings file of a model that asks for Python code: `model_file` (the MLX libraries run that file as the
    model, mlx-vlm without asking) or `auto_map` (classes for the transformers library), also nested. Word lists are left out by name."""
    folder, out = pathlib.Path(folder), []
    for p in sorted({*folder.glob('*.json'), *folder.glob('*/*.json')}):
        if p.name in ('tokenizer.json', 'vocab.json') or p.name.endswith('.index.json'): continue
        try:
            if p.stat().st_size > MAX_JSON: out.append((str(p.relative_to(folder)), 'too large')); continue
            left = [json.loads(p.read_bytes())]
        except (OSError, ValueError, RecursionError): continue   # what cannot be read here, the libraries cannot read either
        while left:
            v = left.pop()
            if isinstance(v, dict):
                left += v.values()
                for k in ('model_file', 'auto_map'):
                    if v.get(k) and isinstance(v[k], str if k == 'model_file' else (dict, list, str)): out.append((str(p.relative_to(folder)), v[k] if k == 'model_file' else dict(auto_map=v[k])))
            elif isinstance(v, list): left += v
    return out


# Kinds of models for which the app holds no program parts (licences/index.json, "left_out"; the reasons are in docs/DEPENDENCIES.md), then other names of the same kinds. Those in
# COPIES are left out only as picture models: as text models mlx-lm loads them with a part of its own (phi_msft is another name of phixtral).
LEFT_OUT = frozenset('''
    bonsai clef colidefics3 colqwen2_5 d1 d1_lfm3_omni d1_lfm3_vl d1_omni decider2 depth_pro_2 embedding_gemma2 ernie5_5_moe ernie_image falcon_perception fastvlm flux2
    flux3 gemma3_embedding gliner2_5 ideogram4 idol indic_ocr jina_vlm k2_horizon laya lfm2_colbert lfm2_embedding lfm2_encoder lfm3_audio lfm3_omni limite llada2_moe
    llada_image llama_bidirec llama_nemotron_vl_embedding locateanything longcat_flash_sparse mage_flow mage_vl mimo_v2 ming_image minicpm_ocr_jev minimax_h3
    minimax_h3_image minimax_m3 ministral3_embedding moge3 molmo_point moondream2 moondream3 moss_image nemotron_h_nano_omni nemotron_labs_diffusion nemotron_parse
    nemotron_parse_v3_5 nemotron_voicechat oxr plamo2vl qwen3_embedding qwen3_vl_embedding qwen_image rfdetr ricursive sam3 sam3_1 sam3d_body sam3d_objects sapiens2
    tipsv2_dpt video_depth_anything xing4_0 yolo11 youtu_vl z_image
    falcon-perception jvlm llava_onevision2 llava_qwen2 moondream1 nemotron_h_omni nemotronh_nano_omni_reasoning_v3 rf-detr sam3.1_video sam3_video
'''.split())
COPIES = frozenset('''
    afm7 baichuan_m1 bailing_hybrid bailing_moe bailing_moe_linear deepseek hunyuan internlm2 iquestloopcoder kimi_k25 kimi_k3 kimi_vl klear lille_130m
    longcat_flash_ngram mimo minicpm nemotron_nas openelm phi3small phi_msft phixtral plamo plamo2 prism_hadamard_qwen35 qwen rwkv7 spark2_5 step3p5 telechat3 youtu_llm
'''.split())


def left_out(cfg, folder=None):
    """A sentence if this model needs something the app does not contain since 0.16.3 because of its licence (docs/DEPENDENCIES.md), else None. Janus and DeepSeek-VL
    (multi_modality) cannot load without OpenCV. MiniCPM-OCR needs it for every picture, but only if its settings ask to measure small writing, which they do not as published."""
    if not isinstance(cfg, dict): return None
    kind, text = str(cfg.get('model_type') or '').lower(), lambda v: v if isinstance(v, str) else ''; auto = cfg.get('auto_map'); archs = cfg.get('architectures')
    d1 = kind.startswith('d1_lfm') or kind in ('lfm2_vl', 'lfm3_vl', 'lfm3_omni') and ('D1Model' in (archs if isinstance(archs, list) else ()) or text(auto.get('AutoModel') if isinstance(auto, dict) else '').endswith('D1Model'))
    if d1 or kind in LEFT_OUT or kind.replace('-', '_') in COPIES and 'vision_config' in cfg:
        return 'Models of type %s need program parts which DENBOX AI does not contain.' % (kind.removeprefix('d1_') + ' (D1)' if d1 else kind)
    needs = kind == 'multi_modality'
    for name in ('preprocessor_config.json', 'processor_config.json') if kind == 'minicpm_ocr' and folder is not None else ():
        v = _read_json(pathlib.Path(folder) / name)[0]; needs |= isinstance(v, dict) and any(isinstance(d, dict) and bool(d.get('adaptive_small_image_upsize')) for d in (v, v.get('image_processor')))
    return 'Models of type %s need the picture library OpenCV%s, which DENBOX AI does not contain.' % (kind, '' if kind == 'multi_modality' else ' with the settings in this folder') if needs else None


def safe_to_load(folder):
    """Right before every load, also of models added earlier: raises ValueError, which every worker shows, if code from the folder could run. An auto_map whose file is not
    there, and is not named in another repository (--), starts nothing: such models worked before and still do."""
    folder = pathlib.Path(folder)
    def there(v):
        if isinstance(v, (dict, list)): return any(map(there, v.values() if isinstance(v, dict) else v))
        return isinstance(v, str) and ('--' in v or (folder / (v.rsplit('.', 1)[0] + '.py')).exists())
    for name, what in own_code(folder):
        if not isinstance(what, dict) or there(what['auto_map']):
            raise ValueError('This model asks for its own program code (%s), which DENBOX AI does not run. Choose another model in Preferences, Models, and remove this one there.' % _safe(name, 40))
    why = left_out(_read_json(folder / 'config.json')[0], folder)
    if why: raise ValueError(why + ' Choose another model in Preferences, Models, and remove this one there.')


def _read_json(p, limit=MAX_JSON):
    """(value, problem). Never raises."""
    try:
        size = p.stat().st_size
        if size > limit: return None, 'is %d MB, more than DENBOX AI reads' % (size >> 20)
        with open(p, 'rb') as r: return json.loads(r.read(limit)), None
    except (OSError, ValueError, UnicodeDecodeError, RecursionError) as e:
        return None, 'is not valid JSON' if not isinstance(e, OSError) else 'cannot be read'


def safetensors_header(p):
    """(tensors {name: (dtype, shape, start, end)}, data_bytes, problem). Checks every tensor: a known dtype, a shape of
    non-negative whole numbers, offsets that fit its shape exactly, inside the file, without overlapping another tensor."""
    try:
        size = p.stat().st_size
        with open(p, 'rb') as r:
            raw = r.read(8)
            if len(raw) < 8: return None, 0, 'is shorter than a safetensors header'
            n = struct.unpack('<Q', raw)[0]
            if n == 0 or n > min(size - 8, MAX_ST_HEADER): return None, 0, 'has a header length (%d bytes) that does not fit the file' % n
            header = json.loads(r.read(n))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return None, 0, 'has a damaged header'
    if not isinstance(header, dict): return None, 0, 'has a header that is not a table of tensors'
    data = size - 8 - n
    out, spans = {}, []
    for name, t in header.items():
        if name == '__metadata__': continue
        if not isinstance(t, dict): return None, data, 'describes tensor %s badly' % _safe(name)
        dt, shape, off = t.get('dtype'), t.get('shape'), t.get('data_offsets')
        if dt not in ST_DTYPES: return None, data, 'uses an unknown number type %s for %s' % (_safe(dt, 20), _safe(name))
        if not isinstance(shape, list) or len(shape) > 16 or any(type(d) is not int or d < 0 for d in shape):
            return None, data, 'has an invalid shape for %s' % _safe(name)
        if not (isinstance(off, list) and len(off) == 2 and all(type(o) is int for o in off) and 0 <= off[0] <= off[1]):
            return None, data, 'has invalid offsets for %s' % _safe(name)
        count = 1
        for d in shape: count *= d
        need = count * ST_DTYPES[dt]
        if need >= 2**63 or off[1] >= 2**63: return None, data, 'claims a size for %s that overflows 64-bit arithmetic' % _safe(name)
        if off[1] - off[0] != need: return None, data, 'gives %s %d bytes where its shape needs %d' % (_safe(name), off[1] - off[0], need)
        if off[1] > data: return None, data, 'is cut short: %s would lie beyond the end of the file' % _safe(name)
        out[name] = (dt, shape, off[0], off[1]); spans.append((off[0], off[1], name))
    spans.sort()
    for (a0, a1, an), (b0, b1, bn) in zip(spans, spans[1:]):
        if b0 < a1: return None, data, 'has tensors %s and %s overlapping' % (_safe(an), _safe(bn))
    end = spans[-1][1] if spans else 0
    if end != data: return None, data, 'is %s: %d bytes of tensor data expected, %d present' % ('truncated' if end > data else 'padded', end, data)
    return out, data, None


class _Reader:
    """Bounded little-endian reader over an open file, for GGUF."""
    def __init__(self, r, size): self.r, self.size, self.pos = r, size, 0
    def take(self, n):
        if n < 0 or self.pos + n > self.size or self.pos + n > GGUF_MAX_HEADER: raise ValueError('runs past the end of the file')
        b = self.r.read(n); self.pos += n
        if len(b) != n: raise ValueError('runs past the end of the file')
        return b
    def skip(self, n):
        if n < 0 or self.pos + n > self.size: raise ValueError('runs past the end of the file')
        self.r.seek(n, 1); self.pos += n
    def u32(self): return struct.unpack('<I', self.take(4))[0]
    def u64(self): return struct.unpack('<Q', self.take(8))[0]
    def string(self, keep=True):
        n = self.u64()
        if n > GGUF_MAX_STRING: raise ValueError('holds a %d-byte string' % n)
        if not keep: self.skip(n); return None
        return self.take(n).decode('utf-8', 'replace')


_GGUF_FIXED = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
_GGUF_FORMAT = {0: '<B', 1: '<b', 2: '<H', 3: '<h', 4: '<I', 5: '<i', 6: '<f', 7: '<?', 10: '<Q', 11: '<q', 12: '<d'}


def _gguf_value(rd, t, keep):
    if t in _GGUF_FIXED:
        b = rd.take(_GGUF_FIXED[t])
        return struct.unpack(_GGUF_FORMAT[t], b)[0] if keep else None
    if t == 8: return rd.string(keep)
    if t == 9:
        inner, n = rd.u32(), rd.u64()
        if inner == 9: raise ValueError('nests arrays, which GGUF metadata does not use')
        if inner in _GGUF_FIXED:
            if n * _GGUF_FIXED[inner] > rd.size - rd.pos: raise ValueError('declares an array larger than the file')
            if keep and n <= 4096: return [struct.unpack(_GGUF_FORMAT[inner], rd.take(_GGUF_FIXED[inner]))[0] for _ in range(n)]   # one number per layer
            rd.skip(n * _GGUF_FIXED[inner]); return None
        if inner != 8: raise ValueError('uses an unknown value type %d' % inner)
        if n > rd.size - rd.pos: raise ValueError('declares an array larger than the file')
        for _ in range(n): rd.string(False)
        return None
    raise ValueError('uses an unknown value type %d' % t)


_GGUF_KEEP = {'general.architecture', 'general.type', 'general.name', 'general.license', 'general.alignment', 'general.file_type',
              'tokenizer.ggml.model', 'tokenizer.chat_template', 'split.no', 'split.count', 'split.tensors.count',
              'clip.projector_type', 'clip.vision.projector_type', 'clip.has_vision_encoder', 'clip.vision.projection_dim'}
_GGUF_NUMBERS = {'layers': 'block_count', 'embedding': 'embedding_length', 'heads': 'attention.head_count', 'kv_heads': 'attention.head_count_kv',
                 'head_size': 'attention.key_length', 'context': 'context_length'}


def gguf_header(p):
    """(facts, problem). Reads the GGUF header: version, counts, the metadata it needs, and each tensor's name, type, shape and
    place, all bounded. The rules are those llama.cpp applies when it loads the file, so a file that ends too early, or whose
    parts do not fit together, is found here and not while loading."""
    try:
        size = p.stat().st_size
        with open(p, 'rb') as r:
            rd = _Reader(r, size)
            if rd.take(4) != b'GGUF': return None, 'does not start with the GGUF signature'
            version = rd.u32()
            if version not in (2, 3): return None, 'uses GGUF version %d, which is not known' % version
            tensors, kvs = rd.u64(), rd.u64()
            # every tensor entry takes at least 8+1+4+8+4+8 bytes and every key at least 8+1+4+1
            if tensors > GGUF_MAX_TENSORS or tensors * 33 > size: return None, 'claims %d tensors, more than a %d-byte file can hold' % (tensors, size)
            if kvs > GGUF_MAX_KV or kvs * 14 > size: return None, 'claims %d metadata entries, more than the file can hold' % kvs
            meta, told = {}, set()
            for _ in range(kvs):
                k = rd.string(); t = rd.u32()
                keep = k in _GGUF_KEEP or k.endswith(tuple(_GGUF_NUMBERS.values()))
                v = _gguf_value(rd, t, keep and k != 'tokenizer.chat_template')
                if k in told: return None, 'gives the setting %s twice' % _safe(k)
                told.add(k)
                if keep: meta[k] = t == 8 if k == 'tokenizer.chat_template' else v
            align = meta.get('general.alignment', 32)
            if not isinstance(align, int) or align <= 0 or align & (align - 1): return None, 'declares an invalid alignment'
            names, types, places, expected = set(), {}, [], 0
            for _ in range(tensors):
                name = rd.string()
                if len(name) >= 64: return None, 'gives a tensor a name of %d characters' % len(name)
                if name in names: return None, 'holds tensor %s twice' % _safe(name)
                names.add(name); dims = rd.u32()
                if dims > 4: return None, 'gives a tensor %d dimensions' % dims
                shape = [rd.u64() for _ in range(dims)]; kind, offset = rd.u32(), rd.u64()
                if kind not in GGUF_TYPES: return None, 'stores %s as number type %d, which this engine does not read' % (_safe(name), kind)
                label, block, width = GGUF_TYPES[kind]; count = 1
                for x in shape: count *= x
                if any(x >= 2**63 for x in shape) or count >= 2**63: return None, 'claims a size for %s that overflows 64-bit arithmetic' % _safe(name)
                if (shape or [1])[0] % block: return None, 'gives %s rows of %d numbers, which %s cannot hold' % (_safe(name), shape[0], label)
                need = count // block * width
                types[label] = types.get(label, 0) + need; places.append((name, offset, need, offset == expected)); expected += -(-need // align) * align
            start = -(-rd.pos // align) * align if tensors else rd.pos
            for name, offset, need, _ in places:
                if start + offset + need > size:
                    return None, 'places a tensor beyond the end of the file (%s ends at byte %d of %d): the file is cut off' % (_safe(name), start + offset + need, size)
            if not all(x[3] for x in places): return None, 'places tensor %s where another one belongs' % _safe(next(x[0] for x in places if not x[3]))
    except ValueError as e:
        return None, str(e)
    except OSError:
        return None, 'cannot be read'
    text = lambda k: meta[k] if isinstance(meta.get(k), str) and meta[k] else None
    arch = text('general.architecture')

    def number(k):
        v = meta.get(k); v = [x for x in v if type(x) is int] if isinstance(v, list) else [v]   # the largest, where layers differ
        return max(v, default=0) if all(type(x) is int and 0 <= x < 2**31 for x in v) and max(v, default=0) else None
    n = {k: number('%s.%s' % (arch, key)) for k, key in _GGUF_NUMBERS.items()} if arch else {}
    if '%s.context_length' % arch in meta and not n['context']: return None, 'states a context length that cannot be'   # llama.cpp ends on 0 or 2^31 without a reason
    if n.get('heads'):
        n['kv_heads'] = n['kv_heads'] or n['heads']
        n['head_size'] = n['head_size'] or (n['embedding'] or 0) // n['heads'] or None
    main = max(types, key=types.get) if types else None   # what most of the weights are stored as; the label in the file is only a claim
    return dict(version=version, tensors=tensors, names=names, architecture=arch, type=text('general.type'), name=text('general.name'),
                projector=dict(kind=text('clip.vision.projector_type') or text('clip.projector_type'), sees=meta.get('clip.has_vision_encoder') is True, width=meta['clip.vision.projection_dim'] if type(meta.get('clip.vision.projection_dim')) is int else None),
                license=text('general.license'), tokenizer=text('tokenizer.ggml.model'), template=bool(meta.get('tokenizer.chat_template')),
                held={d for t in types for d in re.findall(r'\d+', t)[:1]}, quantization=GGUF_FILES.get(meta.get('general.file_type')) if isinstance(meta.get('general.file_type'), int) else None, stored=main, numbers=n,
                split=tuple(meta.get(k) if type(meta.get(k)) is int else None for k in ('split.no', 'split.count', 'split.tensors.count'))), None


def _projector_fault(h, model):
    """Why a picture part does not belong to a model, or ''. Both are headers."""
    p, arch, g = h['projector'], model['architecture'], model['numbers']
    if not p['sees']: return 'is not for pictures'
    if arch not in PROJECTORS: return 'was not used: DENBOX AI knows no picture part for models of type "%s"' % _safe(arch, 40)
    if p['kind'] not in PROJECTORS[arch]: return 'belongs to another kind of model (it is of type "%s", and this model needs %s)' % (_safe(p['kind'] or 'unknown', 40), ' or '.join(sorted(PROJECTORS[arch])))
    if not p['width'] or not g.get('embedding'): return 'cannot be matched: the files do not say which size belongs together'
    if p['width'] != g['embedding']: return 'belongs to a model of another size (its width is %d, that of this model is %d)' % (p['width'], g['embedding'])
    return ''


def _pictures(folder, side, model, facts, caps, add):
    """Pairs the model with its picture part. side: {file name: gguf_header()}. Whether the pair really works is decided by a test."""
    off = lambda why: caps.update(pictures=dict(status='unsupported', why=why)); good = {}
    if not side:
        if model['architecture'] in PROJECTORS: off('This kind of model can read pictures with its picture part (an mmproj file), but none is beside it.')
        return
    for n, (h, bad) in sorted(side.items()):
        why = bad or ('is split, which is not supported' if GGUF_SHARD.match(n) else _projector_fault(h, model))
        if why: add('PROJECTOR_REFUSED', 'note', 'Picture part %s %s.' % (_safe(n), why), file=n); off('The picture part %s %s.' % (_safe(n), why))
        else: good[n] = h
    if not good: return
    if len({(h['name'], h['projector']['kind'], frozenset(h['names'])) for h in good.values()}) > 1:   # one part in several number formats is normal; parts of several models are not
        return off('Several picture parts are there (%s) and it is not certain which one belongs to this model. Keep only the right one.' % ', '.join(_safe(n, 60) for n in sorted(good)))
    order = ['F16', 'BF16', 'F32']; n = min(good, key=lambda n: (order.index(good[n]['stored']) if good[n]['stored'] in order else 9, n)); size = (folder / n).stat().st_size
    facts['projector'] = dict(file=n, kind=good[n]['projector']['kind'], bytes=size); facts['weights_bytes'] += size
    caps['pictures'] = dict(status='declared', why='The picture part %s fits by kind and size. Pictures are switched on only if the model then recognises test pictures on this Mac. DENBOX AI itself has not been tested with a real GGUF picture model yet.' % _safe(n))


def _gguf_model(folder, names, facts, caps, add, beside=()):
    """Finds the one model among GGUF files and checks it. Reads headers only; `add` takes a finding. beside: files next to a file that
    was chosen alone, of which only a picture part is used."""
    sets = {}
    for n in names:
        m = GGUF_SHARD.match(n)
        sets.setdefault((m[1], int(m[3])) if m else (n, 0), {})[int(m[2]) if m else 1] = n
    if len(sets) > 64: return add('SEVERAL_MODELS', 'blocker', 'The folder holds %d different GGUF files.' % len(sets))
    heads = {k: gguf_header(folder / parts[min(parts)]) for k, parts in sets.items()}
    side = {k: h[0] for k, h in heads.items() if h[0] and (h[0]['type'] in ('mmproj', 'adapter', 'imatrix') or h[0]['architecture'] == 'clip')}
    models = [k for k in sets if k not in side]
    sees = lambda h: h['type'] == 'mmproj' or h['architecture'] == 'clip'
    pictures = {sets[k][min(sets[k])]: heads[k] for k, h in side.items() if sees(h)}
    broken = [k for k in models if heads[k][1] and 'mmproj' in sets[k][min(sets[k])].lower()]
    if len(broken) < len(models): pictures.update({sets[k][min(sets[k])]: heads[k] for k in broken}); models = [k for k in models if k not in broken]
    for n in beside[:64]:
        h = gguf_header(folder / n)
        if h[1] or sees(h[0]): pictures[n] = h
    if not models: return add('NOT_A_MODEL', 'blocker', 'This is an addition to a model (%s), not a model that can answer.' % ', '.join(sorted({h['type'] or 'picture part' for h in side.values()})))
    if len(models) > 1:
        return add('SEVERAL_MODELS', 'blocker', 'The folder holds %d GGUF models (%s).' % (len(models), ', '.join(_safe(sets[k][min(sets[k])], 60) for k in sorted(models)[:4]) + ('…' if len(models) > 4 else '')))
    (stem, total), parts = models[0], sets[models[0]]
    facts['file'] = parts[min(parts)]
    if total:
        odd = [i for i in parts if not 1 <= i <= total]
        if odd: add('INTEGRITY_FAILED', 'blocker', '%s has a part number outside 1 to %d.' % (_safe(parts[odd[0]]), total), file=parts[odd[0]])
        missing = total - len(set(parts) - set(odd))
        if missing:
            show = [pathlib.Path('%s-%05d-of-%05d.gguf' % (stem, i, total)).name for i in range(1, min(total, len(parts) + 4) + 1) if i not in parts][:4]
            add('COMPANION_MISSING', 'blocker', '%d of %d parts missing: %s.' % (missing, total, ', '.join(_safe(m) for m in show) + ('…' if missing > len(show) else '')))
    good, seen = {}, set()
    for i in sorted(parts):
        n = parts[i]; g, bad = heads[models[0]] if i == min(parts) else gguf_header(folder / n)
        if bad: add('INTEGRITY_FAILED', 'blocker', '%s %s.' % (n, _stub(folder / n) or bad), file=n); continue
        no, count, _ = g['split']
        if total and (no, count) != (i - 1, total):
            add('INTEGRITY_FAILED', 'blocker', '%s says inside that it is %s, which does not match its name.' % (_safe(n), 'part %d of %d' % (no + 1, count) if no is not None and count else 'not part of a split model'), file=n); continue
        if not total and (count or 0) > 1:
            add('COMPANION_MISSING', 'blocker', '%s is part %d of %d of a split model, but its name does not say so. Put all parts in one folder under their original names.' % (_safe(n), (no or 0) + 1, count), file=n)
        if seen & g['names']: add('INTEGRITY_FAILED', 'blocker', '%s repeats tensor %s of another part.' % (_safe(n), _safe(min(seen & g['names']))), file=n)
        seen |= g['names']; good[i] = g; facts['weights_bytes'] += (folder / n).stat().st_size
    if good and len(good) == (total or 1):
        claimed = {g['split'][2] for g in good.values()} if total else {None}
        if total and claimed != {len(seen)}: add('INTEGRITY_FAILED', 'blocker', 'The parts do not belong together: they hold %d tensors, and the files say %s.' % (len(seen), ' or '.join(str(c) for c in sorted(claimed, key=str))))
        elif not seen: add('INTEGRITY_FAILED', 'blocker', '%s holds no weights.' % _safe(facts['file']))
    g = good.get(1)
    if not g: return   # the first part describes the model
    arch = facts['architecture'] = _safe(g['architecture'], 60) if g['architecture'] else None
    facts['license'] = facts['license'] or (_safe(g['license'], 60) if g['license'] else None)
    stored = {}
    for x in good.values():
        if x['stored']: stored[x['stored']] = stored.get(x['stored'], 0) + len(x['names'])
    label = g['quantization']; held = set().union(*(x['held'] for x in good.values()))   # the label is only a claim: it counts if any weights are stored in so many bits
    if stored and (not label or re.search(r'\d+', label)[0] not in held): label = max(stored, key=stored.get)
    bits = label and re.search(r'\d+', label)
    if label: facts['quantization'] = dict(bits=int(bits[0]), mode=label)
    facts['gguf'] = dict(g['numbers'], parts=len(parts), tensors=len(seen), template=g['template'], tokenizer=_safe(g['tokenizer'], 40) if g['tokenizer'] else None)
    if not arch: add('ARCH_UNRECOGNIZED', 'blocker', '%s does not name its architecture.' % _safe(facts['file']))
    elif g['architecture'] in GGUF_NOT_CHAT: add('NOT_A_MODEL', 'blocker', 'A model of type %s does not answer messages (it is for search, speech, decisions or speeding up another model).' % arch)
    elif g['architecture'] not in GGUF_ARCHS: add('ARCH_UNRECOGNIZED', 'blocker', 'Architecture "%s" is not supported by the built-in llama.cpp engine.' % arch, key=arch)
    if not g['tokenizer']: add('INTEGRITY_FAILED', 'blocker', '%s holds no tokenizer.' % _safe(facts['file']), file=facts['file'])
    if not g['template']: add('TEMPLATE_MISSING', 'warning', 'No chat template was found.')
    _pictures(folder, pictures, g, facts, caps, add)


def _parts(name):
    """The file names of all parts of the split model a file belongs to, or just the file."""
    m = GGUF_SHARD.match(name)
    return [name] if not m else sorted({name, *(m[1] + '-%05d-of-%s%s' % (i, m[3], name[-5:]) for i in range(1, int(m[3]) + 1))})


def _said(head, key):
    """The values of one key in the header of a model card, written on its line or as a list."""
    lines = head.splitlines(); at = next((i for i, l in enumerate(lines) if re.match(key + r':(?:[ \t]|$)', l)), None)
    if at is None: return []
    text = lines[at].partition(':')[2].strip(); found = text[1:-1].split(',') if text[:1] == '[' and text[-1:] == ']' else [text]
    if not text or text[0] == '#': found = [m[1] for m in itertools.takewhile(bool, (re.match(r'[ \t]*-[ \t]+(.*)', l) for l in lines[at + 1:]))]
    found = [v[1:].partition(v[0])[0].strip() if v[:1] in ('"', "'") else re.sub(r'(?:^|\s)#.*', '', v).strip() for v in map(str.strip, found)]
    return [v for v in found if v and v not in ('~', 'null')]


def _license(card):
    """The licence a model card states, as models.details() words it, or None."""
    m = re.match(r'---\s*\n(.*?)\n---', card, re.S)
    if not m: return None
    found = _said(m[1], 'license')
    if found == ['other']: found = _said(m[1], 'license_name') or found
    return ', '.join(found[:3]) or None


def _eos_ids(cfg, gen):
    ids = set()
    for src in (cfg, (cfg.get('text_config') if isinstance(cfg.get('text_config'), dict) else {}), gen):
        v = src.get('eos_token_id') if isinstance(src, dict) else None
        for i in (v if isinstance(v, list) else [v]):
            if type(i) is int: ids.add(i)
    return ids


def inspect(folder, supported=None, memory_gb=None, free=None, room=None):
    """The report for one folder, or for one .gguf file (with its numbered parts beside it). supported: {'lm': [...], 'vlm': [...]}
    model types the built-in runtime loads, or None if that is not known; 'gguf': False if the llama.cpp engine is not in this
    copy. memory_gb: this Mac's memory. room: GB a model may use with the limit that applies now, if that is known; less than 80% of
    the memory refuses nothing, because it can be raised again. free: bytes free where DENBOX AI keeps its data. Returns a plain dict that can be saved as JSON."""
    folder = pathlib.Path(folder); one = None
    if folder.suffix.lower() == '.gguf' and folder.is_file(): one, folder = folder.name, folder.parent
    before = mark(folder / one if one else folder); findings, facts = [], dict(format=None, architecture=None, kind=None, weights_bytes=0, files=0, quantization=None, license=None)
    caps = {}
    report = dict(schema=SCHEMA, scope='built-in MLX runtime of DENBOX AI on this Mac', folder=_safe(one or folder.name, 120), checked=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                  facts=facts, capabilities=caps, findings=findings)

    def finish():
        if mark(folder / one if one else folder) != before: findings.append(changed())
        if free is not None and free < MIN_FREE: findings.append(_f('NO_SPACE', 'blocker', 'This Mac has only %d MB of free space.' % (free // 10**6)))
        blockers = [f for f in findings if f['level'] == 'blocker']
        report['verdict'] = 'blocked' if blockers else 'attention' if any(f['level'] == 'warning' for f in findings) else 'passed'
        order = dict(blocker=0, warning=1, note=2)
        findings.sort(key=lambda f: order[f['level']])
        return report

    def memory():
        # weights plus a working margin, against this Mac
        if memory_gb and facts['weights_bytes']:
            need = facts['weights_bytes'] * 1.15 / 2**30 + 1.5
            facts['memory_estimate_gb'] = round(need, 1)
            most = max(memory_gb * 0.8, room or 0)
            if need > most:
                findings.append(_f('MEMORY_ADMISSION_DENIED', 'blocker', 'Needs about %.1f GB of memory while answering (estimate: weights plus 15%% and 1.5 GB); DENBOX AI plans with %.1f GB for a model on this Mac.' % (need, most)))

    try:
        if not folder.is_dir(): raise OSError
        names = [] if not one else [n for n in _parts(one) if (folder / n).is_file()]   # nothing else in that folder is looked at, except files named as a picture part
        for root, dirs, files in os.walk(folder) if not one else ():
            dirs[:] = [d for d in dirs if not d.startswith('.')]
            for f in files + [d for d in dirs if os.path.islink(os.path.join(root, d))]:
                if not f.startswith('.'): names.append(str(pathlib.Path(root, f).relative_to(folder)))
                if len(names) > MAX_FILES: break
            if len(names) > MAX_FILES: break
    except (OSError, ValueError):
        findings.append(_f('FOLDER_UNREADABLE', 'blocker', 'The folder could not be opened.'))
        return finish()
    if len(names) > MAX_FILES:
        findings.append(_f('TOO_MANY_FILES', 'blocker', 'The folder holds more than %d files.' % MAX_FILES))
        return finish()
    names, wrong = _links(folder, names, one)
    if wrong: findings.extend(wrong); return finish()   # said first and alone: nothing behind a link is opened, and what is missing cannot be told yet
    facts['files'] = len(names)
    shut = [n for n in names if n.lower().endswith(('.safetensors', '.gguf', '.json')) and not os.access(folder / n, os.R_OK)] if os.access(folder, os.R_OK | os.X_OK) else [folder.name]
    if shut: findings.append(_f('NOT_ALLOWED', 'blocker', 'macOS does not let DENBOX AI read %s.' % ', '.join(_safe(n, 60) for n in shut[:3]))); return finish()   # nothing is known about it, so nothing is called damaged
    half = sorted(n for n in names if n.lower().endswith(UNFINISHED))
    if half: findings.append(_f('DOWNLOAD_UNFINISHED', 'note', 'A download seems not to be finished: %s.' % ', '.join(_safe(n, 60) for n in half[:3])))
    top = {n for n in names if '/' not in n}
    lower = {n.lower(): n for n in names}

    card = ''
    for c in ('README.md', 'readme.md', 'MODEL_CARD.md'):
        if c in top:
            try:
                with open(folder / c, 'rb') as r: card = r.read(MAX_CARD).decode('utf-8', 'replace')
            except OSError: pass
            break
    if card and SHELL.search(card):
        findings.append(_f('CARD_COMMANDS', 'note', 'The model card contains commands to run. They were treated as text.'))
    facts['license'] = _safe(_license(card), 60) if _license(card) else None

    try: beside = sorted(p.name for p in folder.iterdir() if one and 'mmproj' in p.name.lower() and p.suffix.lower() == '.gguf' and not p.name.startswith('.') and p.name not in names and p.is_file())
    except OSError: beside = []
    st = sorted(n for n in names if n.endswith('.safetensors'))
    gg = sorted(n for n in names if n.lower().endswith('.gguf'))
    pk = sorted(n for n in names if n.lower().endswith(PICKLES))

    # ---- GGUF: one file, or numbered parts, that hold everything ----
    if gg and not st:
        facts.update(format='GGUF', kind='text'); report['scope'] = 'built-in llama.cpp engine of DENBOX AI on this Mac'
        _gguf_model(folder, gg, facts, caps, lambda code, level, text, **extra: findings.append(_f(code, level, text, **extra)), beside)
        if (supported or {}).get('gguf') is False:
            findings.append(_f('ENGINE_MISSING', 'blocker', 'This copy of DENBOX AI came without the engine for GGUF models.'))
        memory()
        blocked = any(f['level'] == 'blocker' for f in findings)
        caps['text'] = dict(status='unsupported' if blocked else 'declared',
                            why='See the problems below.' if blocked else 'Files check out; a real test answer is made when you use the model.')
        if not facts['license']: findings.append(_f('LICENSE_UNKNOWN', 'note', 'No license is stated in the files.'))
        return finish()

    inner = sorted({str(pathlib.PurePosixPath(n).parent) for n in st if '/' in n and str(pathlib.PurePosixPath(n).parent) + '/config.json' in names} | {str(pathlib.PurePosixPath(n).parent) for n in gg if '/' in n})
    if inner and 'config.json' not in top and not any('/' not in n for n in st + gg):   # one folder too high: said alone, because everything that seems to be missing here is there
        say = ', '.join('“%s”' % _safe(n, 60) for n in inner[:5]) + (' and %d more' % (len(inner) - 5) if len(inner) > 5 else '')
        findings.append(_f('FOLDER_ABOVE', 'blocker', 'The model is in the folder %s inside this one. Choose that folder.' % say if len(inner) == 1 else 'This folder holds several models, in the folders %s. Choose one of them.' % say))
        caps['text'] = dict(status='unsupported', why='The model is one folder further down.' if len(inner) == 1 else 'This is not the folder of one model.'); return finish()

    if not st:
        facts['format'] = 'pickle' if pk else None
        if pk: findings.append(_f('UNSAFE_FORMAT', 'blocker', 'Only pickle-based weights (%s). They can run code when loaded.' % ', '.join(pk[:3])))
        else: findings.append(_f('FORMAT_UNKNOWN', 'blocker', 'No model weights in a format DENBOX AI reads (safetensors).'))
        caps['text'] = dict(status='unsupported', why='No readable weights.')
        return finish()
    facts['format'] = 'safetensors'
    if re.search(r'[\[*?]', str(folder.resolve())):   # MLX looks for the weights with a pattern: it would find none, or those of another folder
        findings.append(_f('FOLDER_NAME', 'blocker', 'The name of this folder, or of one it is in, holds one of the signs [ * ?, with which MLX does not find the weights.'))
    if pk: findings.append(_f('PICKLE_IGNORED', 'note', 'Pickle files are present as well (%s) and will not be opened.' % ', '.join(pk[:3])))

    # ---- config.json: the architecture key and what the model says about itself ----
    cfg, bad = _read_json(folder / 'config.json') if 'config.json' in top else (None, 'is missing')
    if not isinstance(cfg, dict):
        findings.append(_f('CONFIG_INVALID', 'blocker', 'config.json %s.' % (bad or 'does not hold a table of settings')))
        cfg = {}
    mt = cfg.get('model_type')
    archs = cfg.get('architectures') if isinstance(cfg.get('architectures'), list) else []
    facts['architecture'] = _safe(mt, 60) if isinstance(mt, str) and mt.strip() else None
    vision = isinstance(cfg.get('vision_config'), dict)
    facts['kind'] = 'vision' if vision else 'text'
    q = cfg.get('quantization') if isinstance(cfg.get('quantization'), dict) else cfg.get('quantization_config') if isinstance(cfg.get('quantization_config'), dict) else None
    if q: facts['quantization'] = {k: q[k] for k in ('bits', 'group_size', 'mode') if type(q.get(k)) in (int, str)}
    why = left_out(cfg, folder)
    if why: findings.append(_f('LIBRARY_LEFT_OUT', 'blocker', why))
    elif cfg and not facts['architecture']:
        findings.append(_f('ARCH_UNRECOGNIZED', 'blocker', 'config.json does not name a model type%s.'
                           % (' (it lists %s)' % ', '.join(_safe(a, 40) for a in archs[:3]) if archs else '')))
    elif facts['architecture'] and supported is not None:
        known = set(supported.get('vlm' if vision else 'lm') or ()) | (set() if vision else set(supported.get('vlm') or ()))
        if mt not in known:
            findings.append(_f('ARCH_UNRECOGNIZED', 'blocker', 'Model type "%s" is not supported by the built-in MLX runtime%s.'
                               % (facts['architecture'], ' as a picture model' if vision else ''), key=facts['architecture']))
    py = sorted(n for n in names if n.endswith('.py'))
    asks = sorted({n for n, _ in own_code(folder)}) if not one else []
    if asks:
        findings.append(_f('CUSTOM_CODE', 'blocker', '%s ask%s for the publisher\'s own Python code%s, which the built-in runtime does not run.'
                           % (' and '.join(asks), 's' if len(asks) == 1 else '', ' (%s)' % ', '.join(py[:3]) if py else '')))
    elif py:
        findings.append(_f('CODE_IGNORED', 'note', 'Python files are present (%s). Nothing asks for them and they will not be run.' % ', '.join(py[:3])))

    # ---- weights: where the runtime reads them (the top of the folder: model*.safetensors, or any for picture models) ----
    usable = [n for n in st if '/' not in n and (not n.endswith('consolidated.safetensors') if vision else n.startswith('model'))]
    if not usable:
        findings.append(_f('WEIGHTS_MISPLACED', 'blocker', 'Its safetensors files are not where the built-in runtime looks for model weights (found: %s).'
                           % ', '.join(_safe(n, 60) for n in st[:3])))
    # ---- weights: every header checked; shards complete; the index agrees with the files ----
    headers = {}
    for n in st:
        t, data, bad = safetensors_header(folder / n)
        if bad: findings.append(_f('INTEGRITY_FAILED', 'blocker', '%s %s.' % (n, _stub(folder / n) or bad), file=n)); continue
        headers[n] = t; facts['weights_bytes'] += data if n in usable or not usable else 0; odd = sorted({x[0] for x in t.values()} & MLX_UNREAD)
        if odd: findings.append(_f('NUMBERS_UNREAD', 'blocker', '%s stores numbers as %s, which the built-in MLX engine does not read.' % (n, ' and '.join(odd)), file=n))
    sets = {}
    for n in st:
        m = SHARD.match(pathlib.Path(n).name)
        if m: sets.setdefault((str(pathlib.Path(n).parent), m.group(1), int(m.group(3))), set()).add(int(m.group(2)))
    named = set()                         # missing files already reported, so the index check does not repeat them
    for (parent, stem, total), got in sets.items():
        missing = ['%s-%05d-of-%05d.safetensors' % (stem, i, total) for i in range(1, total + 1) if i not in got]
        if missing:
            missing = [str(pathlib.Path(parent, m)) if parent != '.' else m for m in missing]; named.update(missing)
            findings.append(_f('COMPANION_MISSING', 'blocker', '%d of %d weight shards missing: %s.'
                               % (len(missing), total, ', '.join(_safe(m) for m in missing[:4]) + ('…' if len(missing) > 4 else ''))))
    for idx in sorted(n for n in names if n.endswith('.safetensors.index.json')):
        j, bad = _read_json(folder / idx)
        wm = j.get('weight_map') if isinstance(j, dict) else None
        if not isinstance(wm, dict):
            findings.append(_f('INTEGRITY_FAILED', 'blocker', '%s %s.' % (idx, bad or 'has no weight map'), file=idx)); continue
        base = pathlib.Path(idx).parent
        files = {str(base / v) if str(base) != '.' else v for v in wm.values() if isinstance(v, str)}
        absent = sorted(f for f in files if f not in names and f not in named)
        if absent and len(absent) == len(files) and (str(base / 'model.safetensors') if str(base) != '.' else 'model.safetensors') in headers:   # MLX reads that file then, and finds out itself whether a part is missing
            findings.append(_f('INDEX_IGNORED', 'note', '%s belongs to another packing of this model: none of the files it lists is here. The weights are read from model.safetensors.' % idx, file=idx)); continue
        says = j.get('metadata', {}).get('total_size') if isinstance(j.get('metadata'), dict) else None; holds = sum(d[3] - d[2] for f in files for d in headers[f].values()) if files <= headers.keys() else None
        if type(says) is int and holds is not None and holds < says:   # only less is odd: many publishers count this number in other ways
            findings.append(_f('SIZE_DIFFERS', 'warning', '%s expects %.2f GB of weights, but the files hold %.2f GB.' % (idx, says / 2**30, holds / 2**30), file=idx))
        if absent:
            findings.append(_f('COMPANION_MISSING', 'blocker', '%s lists %d weight file%s that %s not in the folder: %s.'
                               % (idx, len(absent), 's' if len(absent) > 1 else '', 'are' if len(absent) > 1 else 'is', ', '.join(absent[:4]) + ('…' if len(absent) > 4 else ''))))
        wrong = [k for k, v in wm.items() if isinstance(v, str) and (str(base / v) if str(base) != '.' else v) in headers
                 and k not in headers[str(base / v) if str(base) != '.' else v]]
        if wrong:
            findings.append(_f('INTEGRITY_FAILED', 'blocker', '%s names %d tensor%s that %s not in the file it points to (first: %s).'
                               % (idx, len(wrong), 's' if len(wrong) > 1 else '', 'are' if len(wrong) > 1 else 'is', _safe(wrong[0])), file=idx))

    # ---- tokenizer, special tokens and chat template ----
    tok = [n for n in TOKENIZERS if n in top] + sorted(n for n in top if n.endswith('.tiktoken'))
    if 'vocab.json' in top and 'merges.txt' in top: tok.append('vocab.json + merges.txt')
    if not tok:
        findings.append(_f('COMPANION_MISSING', 'blocker', 'No tokenizer file (tokenizer.json, tokenizer.model or vocab.json with merges.txt).'))
    tcfg, _ = _read_json(folder / 'tokenizer_config.json') if 'tokenizer_config.json' in top else (None, None)
    tcfg = tcfg if isinstance(tcfg, dict) else {}
    if 'tokenizer.json' in top:
        tj, bad = _read_json(folder / 'tokenizer.json')
        if not isinstance(tj, dict): findings.append(_f('INTEGRITY_FAILED', 'blocker', 'tokenizer.json %s.' % (bad or 'is not a tokenizer'), file='tokenizer.json'))
        else:
            eos = tcfg.get('eos_token'); eos = eos.get('content') if isinstance(eos, dict) else eos
            added = {a.get('content'): a.get('id') for a in (tj['added_tokens'] if isinstance(tj.get('added_tokens'), list) else []) if isinstance(a, dict) and isinstance(a.get('content'), str) and type(a.get('id')) is int}
            gen, _ = _read_json(folder / 'generation_config.json') if 'generation_config.json' in top else (None, None)
            ids = _eos_ids(cfg, gen if isinstance(gen, dict) else {})
            if isinstance(eos, str) and eos in added and ids and added[eos] not in ids:
                findings.append(_f('TOKENIZER_MISMATCH', 'warning', 'The end token %s is number %s in the tokenizer, but the model config expects %s.'
                                   % (_safe(eos, 30), added[eos], ', '.join(str(i) for i in sorted(ids)[:4]))))
    if not (isinstance(tcfg.get('chat_template'), (str, list)) and tcfg.get('chat_template')) and not any(t in top for t in TEMPLATES):
        findings.append(_f('TEMPLATE_MISSING', 'warning', 'No chat template was found.'))

    # ---- pictures: declared by the config, possible only with the processor file ----
    if vision:
        if not any(p in top for p in PROCESSORS):
            findings.append(_f('VISION_INCOMPLETE', 'blocker', 'The config describes a picture model, but the picture processor file (preprocessor_config.json) is missing, so it cannot load.'))
            caps['pictures'] = dict(status='unsupported', why='Picture processor file missing.')
        else:
            caps['pictures'] = dict(status='declared', why='Described by the model; confirmed only by the load test after import.')
    blocked_text = any(f['level'] == 'blocker' for f in findings)
    if blocked_text and caps.get('pictures', {}).get('status') == 'declared':
        caps['pictures'] = dict(status='unsupported', why='The model cannot load until the problems below are fixed.')
    caps['text'] = dict(status='unsupported' if blocked_text else 'declared',
                        why='See the problems below.' if blocked_text else 'Files check out; a real test answer is made when you use the folder.')

    memory()
    if not facts['license']: findings.append(_f('LICENSE_UNKNOWN', 'note', 'No license is stated in the model card.'))
    return finish()


def markdown(r):
    """The report as a readable file. Holds only what inspect() put in the report."""
    words = dict(blocked='Cannot be used yet', attention='Can be used, with warnings', passed='Passed the file checks')
    f = r['facts']
    out = ['# DENBOX AI compatibility report', '', 'Folder: %s  ' % r['folder'], 'Checked: %s, for the %s  ' % (r['checked'], r.get('scope', 'built-in runtime')),
           'Result: **%s**' % words.get(r.get('verdict'), r.get('verdict')), '',
           '| Fact | Value |', '|---|---|']
    for k, label in (('format', 'Format'), ('architecture', 'Architecture'), ('kind', 'Kind'), ('quantization', 'Quantization'),
                     ('weights_bytes', 'Weights'), ('memory_estimate_gb', 'Memory estimate'), ('license', 'License'), ('files', 'Files')):
        v = f.get(k)
        if k == 'weights_bytes': v = '%.2f GB' % (v / 2**30) if v else None
        if k == 'memory_estimate_gb' and v: v = 'about %s GB (estimate, not measured)' % v
        if isinstance(v, dict): v = ', '.join('%s %s' % kv for kv in v.items())
        out.append('| %s | %s |' % (label, v if v not in (None, '') else 'not known'))
    out += ['', '## Capabilities', '']
    for k, c in r['capabilities'].items(): out.append('- %s: %s. %s' % (k, c['status'], c['why']))
    out += ['', '## Findings', '']
    if not r['findings']: out.append('None.')
    for x in r['findings']: out.append('- **%s** (%s): %s  \n  What to do: %s' % (x['code'], x['level'], x['text'], x['action']))
    out += ['', 'Made on this Mac by reading the files only. No code from the folder was run and nothing was sent anywhere.', '']
    return '\n'.join(out)
