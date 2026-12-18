const axios = require('axios');

const GITLAB_API_URL = "https://lnxocpgit1.dev.ocp.banorte.com:5443/api/graphql";

// 🔹 Consulta para obtener los grupos con paginación
const graphqlQuery = `
query($afterGroups: String) {
  groups( after: $afterGroups) {
    nodes {
      fullPath
    }
    pageInfo {
      endCursor
      hasNextPage
    }
  }
}
`;

// 🔹 Consulta para obtener los proyectos de cada grupo con paginación
const projectQuery = `
query($groupFullPath: ID!, $afterProjects: String) {
  group(fullPath: $groupFullPath) {
    projects( after: $afterProjects ) {
      nodes {
        id
        webUrl
        fullPath
        updatedAt,
          qa: mergeRequests(targetBranches: "qa", state: merged) {
          count
        }
          prod: mergeRequests(targetBranches: "main", state: merged) {
          count
        }
        complianceFrameworks {
          nodes {
            name
          }
        }
      }
      pageInfo {
        endCursor
        hasNextPage
      }
    }
  }
}
`;

// 🔹 Función para ejecutar consultas GraphQL
async function queryGitLabGraphQL(query, variables = {}) {
  const headers = {
    "Authorization": `Bearer ${ACCESS_TOKEN}`,
  };

  try {
    const response = await axios.post(GITLAB_API_URL, {
      query: query,
      variables: variables
    }, { 
      headers: headers, 
      httpsAgent: new (require('https')).Agent({ rejectUnauthorized: false }) // Desactivar verificación SSL
    });

    return response.data;
  } catch (error) {
    console.error('Error al hacer la consulta GraphQL:', error);
    throw error;
  }
}

// 🔹 Función para obtener todos los grupos y sus proyectos
async function fetchGroupsAndProjects() {
  let groupCursor = null;  // Cursor para paginar grupos

  do {
    // 🔸 Obtener grupos con paginación
    const variables = groupCursor ? { afterGroups: groupCursor } : {};
    const responseData = await queryGitLabGraphQL(graphqlQuery, variables);
    
    const groupsData = responseData.data.groups;
    for (const group of groupsData.nodes) {
      let projectCursor = null; // Cursor para paginar proyectos

      do {
        // 🔸 Obtener proyectos del grupo con paginación
        const projectVariables = {
          groupFullPath: group.fullPath,
          afterProjects: projectCursor
        };

        const projectResponse = await queryGitLabGraphQL(projectQuery, projectVariables);
        const projectData = projectResponse.data.group.projects;
        for (const project of projectData.nodes) {
          if (project.complianceFrameworks.nodes.length){// > 0 && project.complianceFrameworks.nodes[0].name.includes("dinamico")) {
            console.log(`${group.fullPath}, ${project.webUrl}, ${project.id}, ${project.complianceFrameworks.nodes[0].name}, ${project.updatedAt}, ${project.qa.count}, ${project.prod.count}`);

          }
        }

        projectCursor = projectData.pageInfo.hasNextPage ? projectData.pageInfo.endCursor : null;
      } while (projectCursor);  // 🔹 Paginar proyectos dentro de un grupo
    }

    groupCursor = groupsData.pageInfo.hasNextPage ? groupsData.pageInfo.endCursor : null;
  } while (groupCursor);  // 🔹 Paginar grupos
}

// 🔹 Ejecutar el script
async function run() {
  await fetchGroupsAndProjects();
}

run().catch(console.error);
