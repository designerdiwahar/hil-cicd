pipeline {
    agent any

    stages {
        stage('Run Virtual HIL & UDS Tests') {
            steps {
                sh 'pytest -v --junitxml=results.xml --html=report.html --self-contained-html'
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'results.xml'
            archiveArtifacts artifacts: 'report.html', allowEmptyArchive: true, fingerprint: true
        }
    }
}
