pipeline {
    agent any
    options {
        timestamps()
        timeout(time: 15, unit: 'MINUTES')
    }
    environment {
        IMAGEN = "auditor-red:${env.BUILD_NUMBER}"
    }
    stages {
        stage('Checkout') {
            steps { checkout scm }
        }
        stage('Dependencias') {
            steps {
                sh '''
                    python3 -m venv venv
                    . venv/bin/activate
                    pip install -r requirements.txt -r requirements-dev.txt
                '''
            }
        }
        stage('Calidad de codigo') {
            steps {
                sh '''
                    . venv/bin/activate
                    flake8 src tests --max-line-length=100
                    yamllint -d relaxed ansible config docker-compose.yml
                '''
            }
        }
        stage('Pruebas unitarias') {
            steps {
                sh '. venv/bin/activate && python -m unittest discover -s tests -v'
            }
        }
        stage('Construir imagen') {
            steps { sh 'docker build -t $IMAGEN .' }
        }
        stage('Ansible en modo prueba') {
            steps {
                withCredentials([
                    usernamePassword(credentialsId: 'cisco-lab',
                                     usernameVariable: 'CISCO_USER',
                                     passwordVariable: 'CISCO_PASSWORD')
                ]) {
                    sh '''
                        . venv/bin/activate
                        ansible-playbook -i ansible/inventario.yml \
                            ansible/configurar_interfaz.yml --check
                    '''
                }
            }
        }
        stage('Desplegar y ejecutar') {
            when { expression { env.GIT_BRANCH ==~ /(origin\/)?(main|master)/ } }
            steps {
                withCredentials([
                    usernamePassword(credentialsId: 'cisco-lab',
                                     usernameVariable: 'CISCO_USER',
                                     passwordVariable: 'CISCO_PASSWORD'),
                    string(credentialsId: 'webex-token', variable: 'WEBEX_TOKEN'),
                    string(credentialsId: 'webex-room', variable: 'WEBEX_ROOM_ID')
                ]) {
                    sh '''
                        mkdir -p reportes
                        docker run --rm \
                            -e CISCO_USER -e CISCO_PASSWORD \
                            -e WEBEX_TOKEN -e WEBEX_ROOM_ID \
                            -e RESTCONF_VERIFY \
                            -v "$WORKSPACE/reportes:/app/reportes" $IMAGEN
                    '''
                }
            }
        }
    }
    post {
        always {
            archiveArtifacts artifacts: 'reportes/*', allowEmptyArchive: true
        }
    }
}
