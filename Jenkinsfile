// Jenkins pipeline for the flashcard app.
//
// Jenkins reads this file from the repo on every run. Each `stage` shows up as
// a box in the Jenkins UI: green if it passed, red if it failed. If one stage
// fails, the later ones don't run, so broken code never reaches Azure.
//
// Setup (once, in the Jenkins UI; see docs/JENKINS.md):
//   Credentials:
//     azure-sp         "Username with password": username = appId, password = client secret
//     azure-tenant-id  "Secret text": your Azure tenant ID
//   Values below: copy them from `terraform output jenkinsfile_environment`.

pipeline {
    agent any

    environment {
        ACR_NAME       = 'CHANGE_ME'          // e.g. acrflashcardab12c
        RESOURCE_GROUP = 'rg-flashcard'
        CONTAINER_APP  = 'ca-flashcard'
        IMAGE_NAME     = 'flashcard'
    }

    // Check GitHub for new commits every ~2 minutes. GitHub never needs to
    // reach Jenkins, so Jenkins can stay behind the firewall.
    triggers {
        pollSCM('H/2 * * * *')
    }

    options {
        disableConcurrentBuilds()                        // one deploy at a time
        buildDiscarder(logRotator(numToKeepStr: '20'))   // keep the disk tidy
        timeout(time: 30, unit: 'MINUTES')
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    // Tag every image with the short commit ID, so you can always
                    // tell which commit is running in Azure.
                    env.IMAGE_TAG = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                    env.IMAGE = "${env.ACR_NAME}.azurecr.io/${env.IMAGE_NAME}:${env.IMAGE_TAG}"
                }
                echo "Building ${env.IMAGE}"
            }
        }

        stage('Test') {
            steps {
                // Builds only the "test" stage of the Dockerfile, which runs pytest.
                // If a test fails, the build fails here.
                sh 'docker build --target test -t "$IMAGE_NAME-test:$IMAGE_TAG" .'
            }
        }

        stage('Build') {
            steps {
                sh 'docker build -t "$IMAGE" .'
            }
        }

        stage('Push') {
            steps {
                // withCredentials puts the secrets into environment variables for
                // this block only, and masks them as **** in the log.
                // Note the single quotes around the shell script: the shell expands
                // $AZURE_CLIENT_SECRET, not Groovy, so the secret never lands in
                // the Jenkins build script.
                withCredentials([
                    usernamePassword(credentialsId: 'azure-sp',
                                     usernameVariable: 'AZURE_CLIENT_ID',
                                     passwordVariable: 'AZURE_CLIENT_SECRET'),
                    string(credentialsId: 'azure-tenant-id', variable: 'AZURE_TENANT_ID'),
                ]) {
                    sh '''
                        az login --service-principal \
                          --username "$AZURE_CLIENT_ID" \
                          --password "$AZURE_CLIENT_SECRET" \
                          --tenant "$AZURE_TENANT_ID" --output none
                        az acr login --name "$ACR_NAME"
                        docker push "$IMAGE"
                    '''
                }
            }
        }

        stage('Deploy') {
            steps {
                // Points the Container App at the new image. Azure starts a new
                // revision and switches traffic to it once it's running.
                // (az is still logged in from the Push stage.)
                sh '''
                    az containerapp update \
                      --name "$CONTAINER_APP" \
                      --resource-group "$RESOURCE_GROUP" \
                      --image "$IMAGE" --output none
                    FQDN=$(az containerapp show --name "$CONTAINER_APP" --resource-group "$RESOURCE_GROUP" \
                      --query properties.configuration.ingress.fqdn -o tsv)
                    echo "Deployed $IMAGE to https://$FQDN"
                '''
            }
        }

        stage('Smoke test') {
            steps {
                // Ask the live app if it's healthy. The first request may take a few
                // seconds while Container Apps wakes the app up from zero.
                sh '''
                    FQDN=$(az containerapp show --name "$CONTAINER_APP" --resource-group "$RESOURCE_GROUP" \
                      --query properties.configuration.ingress.fqdn -o tsv)
                    for i in 1 2 3 4 5 6 7 8 9 10; do
                      if curl -fsS "https://$FQDN/api/health"; then echo; exit 0; fi
                      echo "Not ready yet, retrying in 10s..."; sleep 10
                    done
                    echo "App did not become healthy"; exit 1
                '''
            }
        }
    }

    post {
        always {
            // Log out and remove local images so the small VM's disk doesn't fill up.
            sh '''
                az logout || true
                docker logout "$ACR_NAME.azurecr.io" || true
                docker rmi "$IMAGE" "$IMAGE_NAME-test:$IMAGE_TAG" || true
                docker image prune -f || true
            '''
        }
        success {
            echo "Deployed ${env.IMAGE}"
        }
        failure {
            echo 'Pipeline failed. Click the red stage to see its log.'
        }
    }
}
