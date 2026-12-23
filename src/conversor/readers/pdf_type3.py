"""Texto de PDF com fonte Type3 sem ToUnicode (Ghostscript a partir de impressão PScript5).

Cada glifo é um procedimento vetorial; o texto extraído pelo pypdf vira nomes ("/12").
O caractere é obtido pela FORMA do glifo: SHA-256 do procedimento (CharProc) numa tabela
fechada, conferida visualmente glifo a glifo. Glifo fora da tabela, operador de texto não
suportado ou fonte que não seja Type3 interrompem a leitura (nunca há adivinhação).

O gerador desenha o texto regular duas vezes, deslocado ~0,7 pt (o negrito tem glifos
próprios): cópias do mesmo caractere a menos de 1,2 pt são descartadas.
"""
from hashlib import sha256
from io import BytesIO

from pypdf import PdfReader
from pypdf.generic import ContentStream

from conversor.adapters.document_probe import LimitesSondagem
from .text_support import ErroLeitura

# Relatórios BCF (Ghostscript 8.15, fonte Arial convertida em Type3): forma -> (caractere, negrito).
GLIFOS_BCF = {
    'a81507a62b840e84b713a9f45b22dd62c3c4aefe377a38cec0b82d4370c743d0': (' ', False),
    '8439f141d24ce304bf8a3e0abc0411b5cceec8e65d5a8c7ae26cf473a98bebf7': ('#', False),
    '541a8456d4def8920d8fb4e52cc3ee6d7523d7fec35c51023288deb229126d56': ('%', True),
    'f7dc85ff99a91412d2118113f00cbd527d90acbab805fd58f22e031eb2991576': ('&', False),
    'a76e53b054df57cb8fcf80df49e7190c7e7ccd4582d8bf8c6cd13a8b80e4aae9': ('(', False),
    'e8991c97ccea56a3244d5bf05e367637fb0f25901f12dad143269186e0416793': (')', False),
    '18142d6e824762dc83ae7936c0e975297d500b40e4e98e1fbc3b7a3e53782dd7': (',', False),
    'e0ea993cc659bceb62fb85f6f3b7b7eefe914ffe0dec37fed1bfcd8fdc8d94e3': (',', True),
    'a1e5d0f7123a10705e8dac0dbd6749cb65bf732d7673d1990a07d131eab55777': ('-', False),
    '8bac7ec6f5dd7d5bedb49280d84c0945746bb98dc6f19515fc19a46c5c69ec5d': ('.', False),
    'fe642b27d81737d3e7cff1d13211818f6a0d662b533ae0eaa8395e1a39bbe5ac': ('.', True),
    'a174b2585abfbded5d95b1709cf0029fdb48651ebbb37c94a53c960e24a723c6': ('/', False),
    '6225ce7a23ad0791fddf484a1d736879101874861436c3e49d5e9ec116d15136': ('0', False),
    '2b16334c7318fbb9875346d8587bd765d099f2500899f9c1956a948595c3499a': ('0', True),
    'c8844cc026e9e7a1a82601f46c35a5c42b9ab7566361f7eefcd523fce36dd66c': ('1', False),
    'ee3828bbdc4e8cf16b16a9836232d1b070f8a4826ab232e42f53284ce2891911': ('1', True),
    '97b90f307ea2cc268f257bd5796192096a6ffd26ea42ce78e8205dfdcc56ae2a': ('2', False),
    '522b4049fafbf03302560e691e5ea7e3d50f417198137bb2d6987c99d5aac010': ('2', True),
    '223227fa3c109a6fbe2e103edfe446dc627b768a1a3d2d9e65925fb16d11ae15': ('3', False),
    'fd224205062101cb173c359c1d1eeb18877d2644f040aad321beb56e6ceaa8ff': ('3', True),
    '3bdc7b30c29454e0aedc7c3a0f6b71f63eb8199af062253f3bd1525aecc3166d': ('4', False),
    'b069356ef560a42d1ad5d2ffc1c6446bb58c04e09a14c3b7bc282e5191af90c9': ('4', True),
    '408edf2a62a4ddc7da13e8395757f22c855b0241df27f5b75e6661e7c1371705': ('5', False),
    'c3e8717e4330b5f45add0ef7fffdc803737e74ab7e3d32a5219ff2d21b3f015a': ('5', True),
    'ce6c4ef1f0c286873fe141c123a16e288e3f91e44b29e584c851f63973c55b63': ('6', False),
    'bdd270154d2f8019d1409070850abca5239567a56eb34ed48600fdd2a558178a': ('6', True),
    '96e811fe8f89bd379e1d428a66d0e5d33451872acdec5493b079bdf49a52875c': ('7', False),
    'e3a59e8a2d91bc119ee91258a0718aabdd37a3b71373fc34555a5eb9e6be370f': ('7', True),
    'a28f24cd089ef680c75bb0dcbfcd7c30dac3945e28e52143bdc1f636080a72a6': ('8', False),
    'c33c0dd5cb6661878cd2bad888d8ce227404a45b3d72ff28f942f9c53361d3a0': ('8', True),
    '7a0df1e617ad0439f5e541d83ffa82b65c45ff49d2fe992556793a3a73ab9ab0': ('9', False),
    '2fe35142491d48a11a2f02716a961e2e09d557c8035e1fe132e442aec63d1eee': ('9', True),
    '8f287a9ea4226b4306a50a57bbd20fc5d7d8ebd794af48216b9af7e4f5360a42': (':', False),
    '072848ba11bfa01a8edb63ac897c41168d48251827fb413c1401125f570f2d03': (':', True),
    'd55f8b302e528af97ab9919e555c4c0cf584a2391009188e3f9815cffb92e025': ('@', False),
    '3f071de388f39d68b9e1e22f3544bed2afc35b8c0e84d2db52ea8b19da280764': ('A', False),
    'ade9f11abcc2f8e2ab6e4125c5c9d5747500c21205f2f8d07e3ec93d767d551c': ('A', True),
    '697247163ce6b1d2f0136fbf829280c72e341b355258957a9c487688b2191c3e': ('B', False),
    '113fb5260d69744ebe66daeb8392d10202eb1e7bcf87886b0e121ba77767fe94': ('B', True),
    '6e13853970cbc52c7961e40a091b642f27f3c366a84496536548ef33fc9e2b8b': ('C', False),
    '3b55ba6b762af5642fb4a487a9cf169af8f83d2f8c30f953ffa37c94509ba8e5': ('C', True),
    '5f9224b8830d71fbf5c1dc88ce76cab3ca61173f1f5a04ea0352c7e12e9ba87d': ('D', False),
    'e9c388d39b53490ecf8afd7027df9a4e1405b01e9c9eae9efc8ff8c69bab0f69': ('D', True),
    'a277b1ceaf1af6020f816749bd2c5bf80551414cd2a6fb2289c17e46e0f35b05': ('E', False),
    '69d1cd39e3a06c3643370897cf0cb9fa45e527879657629fe9d2fc7cc31d1bbb': ('E', True),
    'c8b553734f575fcedf754b7672c7785ef368ca077f305a1dbd04295e0c84cc88': ('F', False),
    '40c8f829d653455e71e3917d233cf142075ff0423cf537e16a19284844feec21': ('F', True),
    '0971327b522c44ae04a441b69c4cf26a2f2522e34d9425f216288ee1e86912f7': ('G', False),
    '052cdf560ba75d6946ee7b377e6c403b148c25503c43f55bc58314dc03a3642c': ('G', True),
    '37ef670fcbfbf302c4ceeb116205c58eb34d40a6eb765e06ae48c39bccb873b7': ('H', False),
    '700f6af0492a007e320bcd7a6554b60b2b5ba6a155e0f74c442d1e564e087473': ('I', False),
    'cf330f0afaa1fc3a3394b06313f79607478a2028745cb730821cc99bd9edae2c': ('I', True),
    'a54824678dbb500c590137dbf32311e3d90a65797e1f9dc52cfff6c7e6de5940': ('J', True),
    'ef8cbfc1e4029b5c75a628f94ffdb811354582caf5e90600f3e020b2df62616d': ('K', False),
    '948aaf9eaa70a6c01d10f1eecdfc4974526b9fc0c3fdc73b58fd9cb2a0e07d1b': ('L', False),
    '8443553ca579afed645b553951f773a4fb34e2c907c94f5c82855160a03b04aa': ('L', True),
    '661b3ad1e48241797e0e9e8eb8a79482ca5be679bdb6b5f5db75264e11d0802f': ('M', False),
    '94868eef89e73af574c24668a7d5f7f9d4992ee17ce400f916d43970e7e698f7': ('M', True),
    '3730ff8ace366a29b3746fb566145345710decfb3c8d6bfedb1d6a4cbdd22c35': ('N', False),
    '2b8f40d25366caa0c702743017b09fd794ababa1a4fea44aabc917036213e1d7': ('N', True),
    '5867ab6381e30c16f1a26f306dfd090a2b3f2a27fd6ecc9f993e091214d67866': ('O', False),
    '843af72211cf777b3f594f4372e557699b9d079814a506d47eed2ea01c763666': ('O', True),
    '34fe0d143cf69ccc29552702a4d43e9cbcef1f4327efae817f865631b959f549': ('P', False),
    '7572dd00ca3411e3d3e64b345070b347e173e9296e9e84d2b65733e258006279': ('P', True),
    'e526e422765da2e55e6bba9e66dea558516b03a4c4440dfe73d0e7802f3b4fc9': ('Q', False),
    'b016c849990c49104b1400a84780b73e462fc046fb4d0c91ad138316dae4f9be': ('R', False),
    '91b8cdf420fde07ad7101b8a4b38b7fbfc7cb345b3492a9e9490934cf5a5de64': ('R', True),
    '12bc8038249e06d207eee4edf346fad9a532e6bf033a729c218468a921bb642d': ('S', False),
    '9ec02df17d71f4adc9c4d6c17b8718b5524e75ef128fa6e15f21b3b1742bf2dd': ('S', True),
    'fbe7e60c62b7f357cfa6624934563986804ca4f534ab55a25d1ec2dbcca302ce': ('T', False),
    'd94373c051e472b23cc0aa450873ae2117c671487cdd89ea4917dc20e01be216': ('T', True),
    '90f0a133841d79f3b13cb96cd3d060a0ebd264e5a52d7e50012b48e988f271fc': ('U', False),
    'd960ab4f290a1bc078fd37869a634537fb1fd46fee9865853a4b1029fd852513': ('U', True),
    '6b2b18d0026c3fb3267bce6c0427dac34fae32351bb6c6a6fac64b3809e7d4fb': ('V', False),
    '8ea0b6bb74216f1644103d96035c4c2ccd94ed7074816392ba642483993cf485': ('V', True),
    '2efe6a03eefef39ff0b0882a96d3d4063a071a07c5b1d7cbf1ab2c5438fd1551': ('W', False),
    '08d2f08b08a721f3e24a93c43dcf2ba45d0eca68fdb2410ccad4362b6dceb9e2': ('X', False),
    '6ca60a5d9222173fe788c0a8ebcfd7e5a0b6c26453e9f90e77129d3f8e3ed19e': ('Y', False),
    '836cc11f78da7e81dd023dcac76c5ea26f543c61205a4477df5f47f4b1598b09': ('Z', False),
    'e53c78f1708ff35402d2d84a2d0d69043ee2b8e110971f60b39b66c7c9cf1af2': ('_', False),
    'fb7389591b19cb4d9d30e69a5f084f6536e3e89e12f6bf18565f713df4d774f9': ('|', False),
    '829c613366622e3d0c8e2c958873ff5580d8f178548a603f1d737806508bd4dc': ('°', False),
    'f0bfaa36afe46e311be395c5ff0bfca24f65a4bd5e77984079401703c692bed7': ('²', True),
    '46b0e8f7fa16774ed1fe7943f3bd568edf2cfa3626fdf07804a8a889e1e4848b': ('´', False),
    'c2ab039ca769a45b746798c3ad942c7c9c4312a29f740983f8e2aab189abe983': ('À', False),
    '1b849fee9ed87f990d45ddf9b6171ea0a542fa00c866082ca996ca022c09d944': ('Á', False),
    '0bfe2bdfca46f89c0342dbbbfe99bbfc2e3262d65083d068b8856e12fae694b5': ('Ã', False),
    '22fd1b399aed46f0241238af133e9d78caa159baf302d2792fc135b908cf89f3': ('Ã', True),
    '2a31c56e5e7d2341731a84109dc5b7484c78798cc457cf99d4e52d283e8de0b9': ('Ç', False),
    '9a7b70356536c47050b67faa43c87dd633a43c20a762792021901f8719b0e1eb': ('Ç', True),
    '23dcda8ff072e2db9308be60cc591a2ad3ca52fe66f1413ac01c37b6b5141d9e': ('É', False),
    '2cc58a62d55bed8bee42d85efc9485e5fc8e7261627c826d019238cf35654f01': ('Ê', False),
    '310e6e4a48f6d8b28d57d473966e5e79f6df0a600125a92667f889f9041b99f3': ('Í', False),
    '51e1da2e4fe12497f78adc4647608eb375a3930d478ccb78fe0e317c87f84d2a': ('Ó', False),
    '18506a0a91cb0f8e499ce34ac48f207cbcc34abde695cf189517d2523c23e301': ('Ó', True),
    'd1cf6f7daa561d06b623595865bf78c7c2ca1254db946fb8e1fac84e98dacc4d': ('Õ', False),
    '19905e5626bf02ec77b64964c6a4cc27c134afbc82fa87fa056923e1880ace76': ('Õ', True),
    '1c9e329ed360ec4892cca2233c81581b2f8a09b014374a8e14822569d0c6b4bd': ('Ú', False),
}


def _mult(a, b):
    return [a[0]*b[0]+a[1]*b[2], a[0]*b[1]+a[1]*b[3], a[2]*b[0]+a[3]*b[2], a[2]*b[1]+a[3]*b[3],
            a[4]*b[0]+a[5]*b[2]+b[4], a[4]*b[1]+a[5]*b[3]+b[5]]


def abrir(conteudo):
    """PdfReader tolerante à xref (o gerador grava "startxref" deslocado), com os limites do upload."""
    limites = LimitesSondagem()
    if not conteudo.startswith(b'%PDF-') or len(conteudo) > limites.bytes_arquivo:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        pdf = PdfReader(BytesIO(conteudo), strict=False)
        if pdf.is_encrypted or not pdf.pages:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        if len(pdf.pages) > limites.paginas:
            raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
        return pdf
    except ErroLeitura:
        raise
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None


def _fontes(pagina, tabela):
    fontes = {}
    recursos = pagina.get('/Resources')
    recursos = recursos.get_object() if recursos is not None else {}
    fonte_dict = recursos.get('/Font')
    if fonte_dict is None:
        raise ErroLeitura('PDF_TYPE3_FONTE_NAO_SUPORTADA')
    for nome, f in fonte_dict.get_object().items():
        f = f.get_object()
        if f.get('/Subtype') != '/Type3' or '/ToUnicode' in f or list(f.get('/FontMatrix', ())) != [1, 0, 0, 1, 0, 0]:
            raise ErroLeitura('PDF_TYPE3_FONTE_NAO_SUPORTADA')
        procs, codigo, nomes = f['/CharProcs'], 0, {}
        for x in f['/Encoding'].get('/Differences', ()):
            if isinstance(x, int):
                codigo = int(x)
            else:
                nomes[codigo] = str(x)
                codigo += 1
        primeiro, larguras = int(f['/FirstChar']), [float(w) for w in f['/Widths']]
        mapa = {}
        for codigo, glifo in nomes.items():
            if glifo not in procs or not 0 <= codigo - primeiro < len(larguras):
                continue
            mapa[codigo] = (tabela.get(sha256(procs[glifo].get_object().get_data()).hexdigest()),
                            larguras[codigo - primeiro])
        fontes[nome] = mapa
    return fontes


def caracteres(pdf, pagina, tabela=None):
    """[(x, y, caractere, negrito, largura)] em coordenadas da página (tabela padrão: GLIFOS_BCF)."""
    tabela = GLIFOS_BCF if tabela is None else tabela
    limites = LimitesSondagem()
    stream = pagina.get_contents()
    if stream is None:
        return []
    if len(stream.get_data()) > limites.bytes_stream_pdf:
        raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
    fontes = _fontes(pagina, tabela)
    ctm, pilha, tm, fonte, tamanho, entrelinha, saida = [1, 0, 0, 1, 0, 0], [], None, None, 1.0, 0.0, []
    for operandos, op in ContentStream(stream, pdf).operations:
        if op == b'q':
            pilha.append(ctm[:])
        elif op == b'Q':
            ctm = pilha.pop() if pilha else ctm
        elif op == b'cm':
            ctm = _mult([float(x) for x in operandos], ctm)
        elif op == b'BT':
            tm = tlm = [1, 0, 0, 1, 0, 0]
        elif op == b'Tf':
            fonte, tamanho = fontes.get(str(operandos[0])), float(operandos[1])
            if fonte is None:
                raise ErroLeitura('PDF_TYPE3_FONTE_NAO_SUPORTADA')
        elif op == b'Tm':
            tm = tlm = [float(x) for x in operandos]
        elif op == b'TL':
            entrelinha = float(operandos[0])
        elif op in (b'Td', b'TD'):
            tlm = _mult([1, 0, 0, 1, float(operandos[0]), float(operandos[1])], tlm)
            tm = tlm[:]
            if op == b'TD':
                entrelinha = -float(operandos[1])
        elif op == b'T*':
            tlm = _mult([1, 0, 0, 1, 0, -entrelinha], tlm)
            tm = tlm[:]
        elif op in (b'Tj', b'TJ'):
            if fonte is None or tm is None:
                raise ErroLeitura('PDF_TYPE3_TEXTO_SEM_FONTE')
            for item in (operandos[0] if op == b'TJ' else [operandos[0]]):
                if isinstance(item, (int, float)):
                    tm = _mult([1, 0, 0, 1, -float(item) / 1000 * tamanho, 0], tm)
                    continue
                for codigo in bytes(item.original_bytes if hasattr(item, 'original_bytes') else item):
                    glifo, largura = fonte.get(codigo, (None, None))
                    if glifo is None:
                        raise ErroLeitura('PDF_TYPE3_GLIFO_DESCONHECIDO')
                    g = _mult(tm, ctm)
                    saida.append((g[4], g[5], glifo[0], glifo[1], largura * tamanho))
                    tm = _mult([1, 0, 0, 1, largura * tamanho, 0], tm)
        elif op in (b"'", b'"', b'Tc', b'Tw', b'Tz', b'Ts', b'Tr', b'Do', b'BI'):
            raise ErroLeitura('PDF_TYPE3_OPERADOR_NAO_SUPORTADO')
    return saida


def linhas(chars, tolerancia=2.0, lacuna=12.0):
    """[(y, [(x, texto, negrito)])]: cópias sobrepostas descartadas; segmentos separados por lacuna."""
    grade, unicos = {}, []
    for x, y, c, negrito, largura in sorted(chars, key=lambda t: (-t[1], t[0])):
        k = (round(x), round(y))
        if any(abs(x - x2) < 1.2 and abs(y - y2) < 1.2 and c == c2 for dx in (-1, 0, 1) for dy in (-1, 0, 1)
               for x2, y2, c2 in grade.get((k[0] + dx, k[1] + dy), ())):
            continue
        grade.setdefault(k, []).append((x, y, c))
        unicos.append((x, y, c, negrito, largura))
    grupos = []
    for t in sorted(unicos, key=lambda t: -t[1]):
        if grupos and abs(grupos[-1][0] - t[1]) <= tolerancia:
            grupos[-1][1].append(t)
        else:
            grupos.append([t[1], [t]])
    saida = []
    for y, grupo in grupos:
        grupo.sort(key=lambda t: t[0])
        segmentos, fim = [], None
        for x, _, c, negrito, largura in grupo:
            if fim is None or x - fim > lacuna:
                segmentos.append([x, '', negrito])
            elif x - fim > 1.5 and not segmentos[-1][1].endswith(' '):
                segmentos[-1][1] += ' '
            segmentos[-1][1] += c
            segmentos[-1][2] = segmentos[-1][2] and negrito if c != ' ' else segmentos[-1][2]
            fim = x + largura
        saida.append((round(y, 1), [(round(s[0], 1), ' '.join(s[1].split()), s[2]) for s in segmentos if s[1].strip()]))
    return saida
