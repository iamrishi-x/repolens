const express = require('express')
const usersController = require('../controllers/usersController')
const requireAuth = (req, res, next) => next()

const router = express.Router()
router.get('/users', requireAuth, usersController.list)
router.post('/users', usersController.create)
module.exports = router
