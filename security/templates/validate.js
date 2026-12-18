const Validator = require('jsonschema').Validator;
const fs = require('fs');
function validarJSONConSchema(jsonPath, schemaPath) {
    console.log("jsonPath: " + jsonPath + " Schema : " + schemaPath)
    try {
        const jsonfile = fs.readFileSync(jsonPath, 'utf8');
        const jsonStatFile = fs.statSync(jsonPath, 'utf8');
        console.log("jsonPath readFileSync success");
        if (jsonStatFile.size > 0) {

            const json = JSON.parse(jsonfile);
            console.log("jsonPath parse success");
            const schemaFile = fs.readFileSync(schemaPath, 'utf8');
            console.log("schemaFile readFileSync success");
            const schema = JSON.parse(schemaFile);
            console.log("schemaFile parse success");
            let v = new Validator();
            let res = v.validate(json, schema);
            console.log(res);
            if (res.errors.length > 0) {
                process.exit(1);
            }
        } else {
            console.log("Archivo vacio");
        }
        process.exit(0);
    } catch (error) {
        console.log('Error ' + error);
        if (error.toString().indexOf("SyntaxError") >= 0) {
            process.exit(1);
        }
        console.log('No se pudo abrir el archivo ' + error.path);
    }
}
validarJSONConSchema(process.argv[2], process.argv[3]);
process.exit(0);