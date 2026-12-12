import unittest
import json
import sys
import tempfile
from unittest.mock import patch
import importlib.util
import contextlib
import io
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from prompt_opt.catalogo_textual import datos_textuales, preguntas, FORMATOS, construir_textual, evaluar_respuesta


def respuesta_valida(formato, valor):
    tipo=formato['tipo']
    if tipo=='envoltura': return formato['prefijo']+valor+formato['sufijo']
    if tipo=='objeto': return json.dumps({'respuesta':valor},ensure_ascii=False)
    if tipo=='array': return json.dumps([valor],ensure_ascii=False)
    return json.dumps(valor,ensure_ascii=False)


class PruebasCatalogoTextual(unittest.TestCase):
    def test_biblioteca_completa_sin_duplicados_literales(self):
        datos=datos_textuales()
        self.assertEqual(datos['total'],3_200_000)
        for categoria in datos['opciones']:
            self.assertEqual(len(categoria),20)
            self.assertEqual(len(set(categoria)),20)

    def test_banco_separado_y_familias_balanceadas(self):
        banco=preguntas()
        self.assertEqual(len({q['id'] for q in banco}),48)
        self.assertEqual(len({q['pregunta'] for q in banco}),48)
        for conjunto in ('busqueda','reservado'):
            grupo=[q for q in banco if q['conjunto']==conjunto]
            self.assertEqual(len(grupo),24)
            for familia in {q['familia'] for q in grupo}:
                self.assertEqual(sum(q['familia']==familia for q in grupo),4)

    def test_todos_los_formatos_y_preguntas(self):
        for formato in FORMATOS:
            for pregunta in preguntas():
                with self.subTest(formato=formato['nombre'],pregunta=pregunta['id']):
                    respuesta=respuesta_valida(formato,pregunta['esperada'])
                    self.assertTrue(evaluar_respuesta(respuesta,formato,pregunta['esperada'])['acierto'])
                    self.assertFalse(evaluar_respuesta(respuesta_valida(formato,'incorrecto'),formato,pregunta['esperada'])['acierto'])
                    self.assertFalse(evaluar_respuesta('Explicación: '+respuesta,formato,pregunta['esperada'])['acierto'])

    def test_json_no_admite_claves_extra_duplicadas_o_tipo_numerico(self):
        for respuesta in ('{"respuesta":"4","extra":1}','{"respuesta":"3","respuesta":"4"}','{"respuesta":4}','["4"]','```json\n{"respuesta":"4"}\n```'):
            self.assertFalse(evaluar_respuesta(respuesta,FORMATOS[1],'4')['formato'])

    def test_formato_valido_con_contenido_incorrecto(self):
        resultado=evaluar_respuesta('{"respuesta":"14"}',FORMATOS[1],'4')
        self.assertTrue(resultado['formato'])
        self.assertFalse(resultado['contenido'])

    def test_prompt_extremos_sin_incluir_solucion(self):
        pregunta={'pregunta':'Haz la tarea de ejemplo.','esperada':'SECRETO_NO_ENVIAR'}
        for indice in (0,3_199_999):
            prompt=construir_textual(indice,pregunta)
            self.assertNotIn(pregunta['esperada'],prompt)
            self.assertIn('Pregunta: '+pregunta['pregunta'],prompt)
        self.assertIn(datos_textuales()['opciones'][0][19],construir_textual(3_199_999,pregunta))

    def test_ejecutor_separa_reservado_y_cuenta_consultas(self):
        ruta=Path(__file__).resolve().parents[1]/'ejecutar_catalogo_textual.py'
        spec=importlib.util.spec_from_file_location('ensayo_textual',ruta)
        modulo=importlib.util.module_from_spec(spec);spec.loader.exec_module(modulo)
        class ClientePrueba:
            def __init__(self,*args,**kwargs): pass
            def completar(self,prompt): return 'respuesta de prueba'
        with tempfile.TemporaryDirectory() as carpeta:
            argv=['ensayo','--ejecutar','--candidatos','2','--preguntas','2','--presupuesto','28','--salida',carpeta]
            with patch.object(sys,'argv',argv),patch.object(modulo,'ClienteOllama',ClientePrueba),contextlib.redirect_stdout(io.StringIO()):
                modulo.main()
            resumen=json.loads((Path(carpeta)/'resumen_ensayo.json').read_text(encoding='utf-8'))
            llamadas=[json.loads(linea) for linea in (Path(carpeta)/resumen['llamadas']).read_text(encoding='utf-8').splitlines()]
            self.assertEqual(len(llamadas),28)
            self.assertEqual(resumen['estado'],'completo')
            self.assertTrue(all(r['pregunta']['conjunto']=='busqueda' for r in llamadas[:4]))
            self.assertTrue(all(r['pregunta']['conjunto']=='reservado' and r['indice']==resumen['ganador'] for r in llamadas[4:]))

    def test_error_de_transporte_se_guarda_sin_inventar_acierto(self):
        ruta=Path(__file__).resolve().parents[1]/'ejecutar_catalogo_textual.py'
        spec=importlib.util.spec_from_file_location('ensayo_textual_error',ruta)
        modulo=importlib.util.module_from_spec(spec);spec.loader.exec_module(modulo)
        class ClienteError:
            def __init__(self,*args,**kwargs): pass
            def completar(self,prompt): raise ConnectionError('sin servicio')
        with tempfile.TemporaryDirectory() as carpeta:
            with patch.object(sys,'argv',['ensayo','--ejecutar','--salida',carpeta]),patch.object(modulo,'ClienteOllama',ClienteError),contextlib.redirect_stdout(io.StringIO()),self.assertRaises(SystemExit):
                modulo.main()
            resumen=json.loads((Path(carpeta)/'resumen_ensayo.json').read_text(encoding='utf-8'))
            self.assertEqual(resumen['estado'],'interrumpido')
            self.assertEqual(resumen['consultas_intentadas'],1)
            registro=json.loads((Path(carpeta)/resumen['llamadas']).read_text(encoding='utf-8'))
            self.assertNotIn('evaluacion',registro)


if __name__=='__main__': unittest.main()
