var tkn = process.env.ACCESS_TOKEN;
var myHeaders = new Headers();
myHeaders.append("Content-Type", "application/json");
myHeaders.append("Authorization", "Bearer " + tkn);
process.env['NODE_TLS_REJECT_UNAUTHORIZED'] = "0";
const fs = require('fs');
const axios = require('axios');

// Get data from GraphQL
const getGraphQL = async (data) => {
  var raw = JSON.stringify({ "query": data.query });

  var requestOptions = {
    method: 'POST',
    headers: myHeaders,
    body: raw,
    redirect: 'follow'
  };

  const response = await fetch(process.env.CI_SERVER_URL + "/api/graphql", requestOptions)
    .catch((error) => {
      console.log(error)
    });

  if (!response)
    return;
  const responseJSON = await response.json();
  return responseJSON;
}

async function run() {
  let query =
    `query {
    project(fullPath: "${process.env.CI_PROJECT_PATH}") {
      id
      pipeline(iid: ${process.env.CI_PIPELINE_IID}){ 
        downstream { 
          edges { 
            node { 
              jobArtifacts{ 
                name, 
                downloadPath 
              }
            }
          }             
        } 
      } 
    }
  }`;
  console.log(query);
  let jData = await getGraphQL({ query: query });
  console.log(jData);
  //console.log(jData.data.project.pipeline.downstream.edges);


  let splitProject = jData.data.project.id.split("Project/");
  let idProject = 0;
  if (splitProject.length > 1) {
    idProject = jData.data.project.id.split("Project/")[1];
    console.log("project id: ");
    console.log(idProject);
  }
  else {
    console.log("Error al obtener project id");
    return;
  }


  let url = process.env.CI_SERVER_URL;
  jData.data.project.pipeline.downstream.edges.forEach(element => {
    //console.log(element.node.jobArtifacts);

    var arrDownload = []
    element.node.jobArtifacts.forEach(element => {
      //console.log(element.name);
      if (element.name.endsWith(".json") || element.name.endsWith(".xml.gz")) {
        element.urlBrowser = url + element.downloadPath;
        let idJob = element.downloadPath.split("/jobs/")[1].split("/")[0];
        element.path = "/api/v4/projects/" + idProject + "/jobs/" + idJob + "/artifacts";
        element.url = url + element.path;
        element.fullURL = element.url + "/" + element.name;
        arrDownload.push(element);
      }
    });

    // Elementos a descargar
    downloadFiles(arrDownload);
  });
}

async function downloadFiles(arrFiles) {
  console.log("downloadFiles");
  console.log(arrFiles);

  // Create folder artifacts
  let folderName = "artifacts/";
  if (!fs.existsSync(folderName)) {
    fs.mkdirSync(folderName);
  }
  else {
    // Clear folder

  }

  arrFiles.forEach(async function (item) {
    console.log("Download...");
    console.log(item);

    if (!item)
      return;

    console.log("item.fullURL: " + item.fullURL);

    let localFile = item.name;
    console.log("localFile: " + localFile);

    // Los archivos .gz fallan
    if (localFile.endsWith(".gz"))
      return;

    try {
      axios.get(item.fullURL, {
        responseType: 'stream',
        headers: { 'PRIVATE-TOKEN': tkn }
        //headers: { 'Authorization': "Bearer "+tkn }
      }).then(response => {
        response.data.pipe(fs.createWriteStream(localFile))
        console.log("Download Completed");
      });
    }
    catch (error) {
      console.log("error: ");
      console.log(error);
    }
  });
}

run();