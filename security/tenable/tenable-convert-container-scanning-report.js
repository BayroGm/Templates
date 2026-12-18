const fs = require('fs');
const tenable = require('./tenable-scanning-report.json');
let vulnerabilidades = [],
	fixes = [],
	horaInicial = new Date(tenable.ScanTime),
	horaFinal = new Date(tenable.EndTime);
/**
 * 
 * Este fragmento de código JavaScript se encarga de procesar y convertir datos relacionados con un informe de escaneo de contenedores, específicamente para adaptarlo a un formato compatible con GitLab.
 * A continuación, se detalla el propósito y funcionamiento del código:
 * Definición de Estructura de Datos: Al principio, se define un tipo de objeto GitLab mediante un comentario que actúa como documentación. Este objeto representa la estructura esperada para los datos de salida, incluyendo detalles como la versión de GitLab, información sobre el escáner y el analizador utilizados, recursos escaneados, tipo de escaneo, tiempos de inicio y fin, estado del escaneo, vulnerabilidades encontradas y remedios sugeridos.
 * Creación del Objeto gitlab: Se crea un objeto literal gitlab que sigue la estructura definida anteriormente. Este objeto se rellena con datos específicos, como la versión de GitLab, detalles del escáner y el analizador (incluyendo sus identificadores, nombres, versiones, proveedores y URLs), el tipo de escaneo (container_scanning), los tiempos de inicio y fin del escaneo, el estado del escaneo (success), y listas de vulnerabilidades y remedios. Los tiempos de inicio y fin se formatean para coincidir con un patrón específico de fecha y hora.
 * Manejo de Fechas: Para los campos start_time y end_time, se utiliza el método toISOString() de objetos Date para obtener una representación en string de la fecha y hora actuales en formato ISO 8601. Luego, se emplea el método match() con una expresión regular para extraer solo la parte deseada de la fecha y hora (omitir los milisegundos y la zona horaria).
 * Escritura de Archivo: Finalmente, el objeto gitlab se convierte a una cadena JSON mediante JSON.stringify() y se escribe en un archivo llamado convert.json usando fs.writeFileSync(). Esto efectivamente guarda la estructura de datos en un archivo en el formato deseado, listo para ser utilizado o compartido según sea necesario.
 * Este código es un ejemplo de cómo se pueden manipular y transformar datos en JavaScript para cumplir con formatos específicos requeridos por herramientas o plataformas, en este caso, GitLab para informes de escaneo de contenedores.
 */
if (tenable.Vulnerabilities.length > 0) {

	let ranking = 'Info';
	tenable.Vulnerabilities.forEach(vulnerabilidad => {

		if (vulnerabilidad.Severity == 'Low') {
			ranking = vulnerabilidad.Severity;
		}
		if (vulnerabilidad.Severity == 'Medium') {
			ranking = vulnerabilidad.Severity;
		}
		if (vulnerabilidad.Severity == 'High') {
			ranking = vulnerabilidad.Severity;
		}
		if (vulnerabilidad.Severity == 'Critical') {
			ranking = vulnerabilidad.Severity;
		}
		// Crear una cadena que relacione el Name con sus respectivas SoftwareResolutionVersions
		let namesLibs = vulnerabilidad.Software.map(software => software.Name).join(', ');

		let namesWithVersions = vulnerabilidad.Software.map(software => 
			`${software.Name} (${software.Version})`
		).join(', ');

		// let namesWithSolVersions = 'PRUEBA';
		// let namesWithSolVersions = vulnerabilidad.Software.map(software => 
		// 	`${software.Name} (${software.SoftwareResolutionVersions.join(', ')})`
		// ).join(', ');

		// console.log('Software:', vulnerabilidad.Software);

		let namesWithSolVersions = (vulnerabilidad.Software || []).map(software => 
			`${software.Name} (${(software.SoftwareResolutionVersions || []).join(', ')})`
		).join(', ');
		
		vulnerabilidades.push({
			'id': vulnerabilidad.Id,
			'category': 'container_scanning',
			'name': (vulnerabilidad.Id ? vulnerabilidad.Id : '') + ' ' + (namesWithVersions ? namesWithVersions : ''),
			'message': (namesWithSolVersions ? ' UPDATE VERSION : '+ namesWithSolVersions : ''),
			'description': vulnerabilidad.Description,
			'cve': vulnerabilidad.Id,
			'severity': ranking,
			'confidence': 'Unknown',
			'solution':  vulnerabilidad.Remediation ? vulnerabilidad.Remediation : 'Unknown',
			'scanner': {
				'id': 'tenable',
				'name': 'tenable',
			},
			'location': {
				'dependency': {
					'package': {
						'name': (namesWithVersions ? namesWithVersions : '')
					},
					'version': vulnerabilidad.Software[0]?.Version ?? ''
				},
				'image': process.env.IMAGE != '' ? process.env.IMAGE : 'Verificar que sea del catálogo de redhat.',
				'operating_system': tenable.OperatingSystem
			},
			'identifiers': [{
				'type': 'cve',
				'name': namesLibs,
				'value': vulnerabilidad.Id,
				'url': vulnerabilidad.Link
			}],
			'links': [{
				'url': vulnerabilidad.Link
			}]
		});
		let aux = [];
		let cves = vulnerabilidad.Id.split(' ');
		cves.forEach(function(cve, idx) {
			if (cve !== '' && cve.indexOf('CVE') >= 0) {
				aux.push({
					'id': cve.slice(cve.indexOf('CVE')),
					'cve': cve.slice(cve.indexOf('CVE'))
				});
			}
		});
		fixes.push({
			'fixes': aux,
			'summary': (vulnerabilidad.Id + ' ' + (vulnerabilidad.Software.length > 0 ? vulnerabilidad.Software[0].Version : '') + ' -> ' + (vulnerabilidad.Software.length > 0 && vulnerabilidad.Software[0].SoftwareResolutionVersions ? vulnerabilidad.Software[0].SoftwareResolutionVersions[0] : vulnerabilidad.Software[0].Path || '')),
			'diff': '1'
		});
	});

}
// 'summary': (vulnerabilidad.Id + ' ' + (vulnerabilidad.Software.length > 0 ? vulnerabilidad.Software[0].Version : '') + ' -> ' + (vulnerabilidad.Software.length > 0 && vulnerabilidad.Software[0].SoftwareResolutionVersions.length > 0 ? vulnerabilidad.Software[0].SoftwareResolutionVersions[0] : '')),
// 'summary': vulnerabilidad.Id,

/**
 * Represents the GitLab object.
 * @typedef {Object} GitLab
 * @property {string} version - The version of GitLab.
 * @property {Object} scan - The scan details.
 * @property {Object} scan.scanner - The scanner details.
 * @property {string} scan.scanner.id - The ID of the scanner.
 * @property {string} scan.scanner.name - The name of the scanner.
 * @property {string} scan.scanner.version - The version of the scanner.
 * @property {Object} scan.scanner.vendor - The vendor details of the scanner.
 * @property {string} scan.scanner.vendor.name - The name of the scanner vendor.
 * @property {string} scan.scanner.url - The URL of the scanner.
 * @property {Object} scan.analyzer - The analyzer details.
 * @property {string} scan.analyzer.id - The ID of the analyzer.
 * @property {string} scan.analyzer.name - The name of the analyzer.
 * @property {string} scan.analyzer.version - The version of the analyzer.
 * @property {Object} scan.analyzer.vendor - The vendor details of the analyzer.
 * @property {string} scan.analyzer.vendor.name - The name of the analyzer vendor.
 * @property {string} scan.analyzer.url - The URL of the analyzer.
 * @property {string} scan.scanned_resources - The scanned resources.
 * @property {string} scan.type - The type of scan.
 * @property {string} scan.start_time - The start time of the scan.
 * @property {string} scan.end_time - The end time of the scan.
 * @property {string} scan.status - The status of the scan.
 * @property {Array} vulnerabilities - The vulnerabilities.
 * @property {Array} remediations - The remediations.
 */
let gitlab = {
	'version': '15.0.1',
	'scan': {
		'scanner': {
			'id': 'tenable-cloud-security-scanner',
			'name': 'Container Scanning',
			'version': tenable.Version,
			'vendor': {
				'name': 'Tenable'
			},
			'url': 'https://www.tenable.com/cloud-security'
		},
		'analyzer': {
			'id': 'tenable-cloud-security-scanner',
			'name': 'Container Scanning',
			'version': tenable.Version,
			'vendor': {
				'name': 'Tenable'
			},
			'url': 'https://www.tenable.com/cloud-security'
		},
		'scanned_resources': '',
		'type': 'container_scanning',
		'start_time': horaInicial.toISOString().match(/\d{4}-\d{2}-\d{2}T\d{2}\:\d{2}\:\d{2}/)[0],
		'end_time': horaFinal.toISOString().match(/\d{4}-\d{2}-\d{2}T\d{2}\:\d{2}\:\d{2}/)[0],
		'status': 'success'
	},
	vulnerabilities: vulnerabilidades,
	remediations: fixes,
};
fs.writeFileSync('convert.json', JSON.stringify(gitlab));