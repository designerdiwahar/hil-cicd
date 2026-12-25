pipeline {
    agent any

    stages {
        stage('Checkout Code') {
            steps {
                git branch: 'main', url: 'https://github.com'
            }
        }

        stage('Run Virtual HIL & UDS Tests') {
            steps {
                sh 'pytest -v --junitxml=results.xml --html=report.html --self-contained-html'
            }
        }
    }

    post {
        always {
            junit 'results.xml'
            archiveArtifacts artifacts: 'report.html', fingerprint: true
        }
    }
}
